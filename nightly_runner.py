"""End-to-end peculiar-velocity anomaly detector.

Connects to the Fink stream, filters SN Ia alerts, detects light-curve peaks
from the in-alert prv_candidates history, computes the standard-candle vs
host-galaxy redshift mismatch, and opens a GitHub issue + CSV row per unique
anomalous object.

Usage:
    .venv/bin/python nightly_runner.py [--dry-run]

Scheduled nightly by .github/workflows/nightly.yml.
"""

from __future__ import annotations

import argparse
import os
import sys
import time

from confluent_kafka import OFFSET_BEGINNING
from dotenv import load_dotenv
from fink_client.consumer import AlertConsumer

import anomaly_log
from fink_connection import build_config, is_sn_ia
from galactic_extinction import ExtinctionLookupError, r_band_extinction
from github_issues import GitHubIssueClient
from light_curve import extract_peak_for_anomaly
from physics_engine import compute_anomaly
from redshift_resolver import resolve_z

load_dotenv()

MAX_RUNTIME_SECONDS = 30 * 60
CONSECUTIVE_EMPTY_POLLS_BEFORE_EXIT = 6
POLL_TIMEOUT_SECONDS = 10
BROKER_CONNECT_TIMEOUT_SECONDS = 30


def _rewind_to_beginning(consumer, partitions) -> None:
    for partition in partitions:
        partition.offset = OFFSET_BEGINNING
    consumer.assign(partitions)


def _require_broker(consumer) -> None:
    """Raise KafkaException if the broker is unreachable.

    Polling an unreachable broker just returns no alerts, which would otherwise
    look like a quiet night.
    """
    consumer._consumer.list_topics(timeout=BROKER_CONNECT_TIMEOUT_SECONDS)


def _keep_best_measurement(measured: dict, object_id: str, new: tuple) -> None:
    """Keep one measurement per object: a flagged one if any, else the newest."""
    def rank(measurement):
        alert, result, _ = measurement
        return result.is_anomaly, alert["candidate"]["jd"]

    if object_id not in measured or rank(new) > rank(measured[object_id]):
        measured[object_id] = new


def main(dry_run: bool = False) -> int:
    config = build_config()
    topics = os.getenv("FINK_TOPICS", "fink_sn_candidates_ztf").split(",")
    survey = os.getenv("FINK_SURVEY", "ztf")

    client: GitHubIssueClient | None = None
    seen_object_ids: set[str]
    if dry_run:
        print("[DRY-RUN] No GitHub issues will be opened. Measurements are still saved for the dashboard.", file=sys.stderr)
        seen_object_ids = set()
        # Consumers in one group split the alerts, so stay out of the live group.
        config["group.id"] += "_dryrun"
    else:
        gh_token = os.getenv("GITHUB_TOKEN")
        gh_repo = os.getenv("GITHUB_REPO")
        if not gh_token or not gh_repo:
            print(
                "GITHUB_TOKEN and GITHUB_REPO must be set in .env for live runs. "
                "Use --dry-run to test without them.",
                file=sys.stderr,
            )
            return 1
        client = GitHubIssueClient(gh_token, gh_repo)
        seen_object_ids = client.reported_object_ids()
        print(
            f"Loaded {len(seen_object_ids)} existing anomaly issues for dedup.",
            file=sys.stderr,
        )

    consumer = AlertConsumer(
        topics,
        config,
        survey=survey,
        # Re-read every alert the broker still has, so that a run that failed
        # partway is made up for by the next one.
        on_assign=_rewind_to_beginning,
    )
    print(f"Subscribed to topics: {topics} (survey={survey})", file=sys.stderr)

    stats = {
        "alerts_polled": 0,
        "ia_after_filter": 0,
        "past_peak": 0,
        "host_resolved": 0,
        "dust_lookup_failed": 0,
        "anomalies_flagged": 0,
    }
    measured: dict[str, tuple] = {}  # objectId -> (alert, result, peak)
    start = time.time()
    empty_polls = 0

    try:
        _require_broker(consumer)
        while True:
            if time.time() - start > MAX_RUNTIME_SECONDS:
                print("Wall-clock cap reached, exiting.", file=sys.stderr)
                break

            topic, alert, key = consumer.poll(timeout=POLL_TIMEOUT_SECONDS)
            if alert is None:
                empty_polls += 1
                if empty_polls >= CONSECUTIVE_EMPTY_POLLS_BEFORE_EXIT:
                    print(
                        f"Topic drained ({empty_polls} consecutive empty polls), exiting.",
                        file=sys.stderr,
                    )
                    break
                continue
            empty_polls = 0
            stats["alerts_polled"] += 1

            if not is_sn_ia(alert):
                continue
            stats["ia_after_filter"] += 1

            peak = extract_peak_for_anomaly(alert)
            if peak is None:
                continue
            stats["past_peak"] += 1

            z_host = resolve_z(alert)
            if z_host is None:
                continue
            stats["host_resolved"] += 1

            candidate = alert["candidate"]
            try:
                extinction_mag = r_band_extinction(candidate["ra"], candidate["dec"])
            except ExtinctionLookupError as e:
                print(f"Skip {alert['objectId']}: {e}", file=sys.stderr)
                stats["dust_lookup_failed"] += 1
                continue

            result = compute_anomaly(peak.peak_magpsf, z_host, extinction_mag)
            object_id = alert["objectId"]
            _keep_best_measurement(measured, object_id, (alert, result, peak))
            if not result.is_anomaly:
                continue

            if object_id in seen_object_ids:
                print(f"Skip duplicate: {object_id}", file=sys.stderr)
                continue

            if dry_run:
                print(
                    f"[DRY-RUN] Would flag {object_id} "
                    f"v_pec={result.peculiar_velocity_kms:+.0f} km/s "
                    f"significance={result.significance_sigma:+.1f} sigma",
                    file=sys.stderr,
                )
            else:
                assert client is not None
                issue_number = client.open_anomaly_issue(alert, result, peak)
                anomaly_log.append(alert, result, peak)
                print(
                    f"Opened issue #{issue_number} for {object_id} "
                    f"v_pec={result.peculiar_velocity_kms:+.0f} km/s",
                    file=sys.stderr,
                )
            seen_object_ids.add(object_id)
            stats["anomalies_flagged"] += 1
    except KeyboardInterrupt:
        print("Interrupted by user.", file=sys.stderr)
    finally:
        consumer.close()
        anomaly_log.append_measurements(
            list(measured.values()),
            path=anomaly_log.DRY_RUN_MEASUREMENTS_PATH
            if dry_run
            else anomaly_log.MEASUREMENTS_PATH,
        )

    runtime = time.time() - start
    mode = "DRY-RUN" if dry_run else "LIVE"
    print(
        f"\n=== Summary ({mode}) ===\n"
        f"runtime:           {runtime:.1f}s\n"
        f"alerts polled:     {stats['alerts_polled']}\n"
        f"after Ia filter:   {stats['ia_after_filter']}\n"
        f"past peak:         {stats['past_peak']}\n"
        f"host resolved:     {stats['host_resolved']}\n"
        f"dust lookup fails: {stats['dust_lookup_failed']}\n"
        f"SNe measured:      {len(measured)}\n"
        f"anomalies flagged: {stats['anomalies_flagged']}",
        file=sys.stderr,
    )
    if stats["dust_lookup_failed"]:
        print("Some supernovae were skipped because dust lookups failed.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run end-to-end without opening GitHub issues or writing anomalies.csv.",
    )
    args = parser.parse_args()
    sys.exit(main(dry_run=args.dry_run))
