"""Append rows to local CSVs.

anomalies.csv records flagged anomalies from live runs. measurements.csv records
every supernova measured in live runs, flagged or not, and is committed by the
nightly GitHub Actions job. Dry runs write the same rows to a separate, gitignored
file so they never conflict with it. The dashboard reads both.
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path

from light_curve import PeakInfo
from physics_engine import AnomalyResult

LOG_PATH = Path("anomalies.csv")
MEASUREMENTS_PATH = Path("measurements.csv")
DRY_RUN_MEASUREMENTS_PATH = Path("dry_run_measurements.csv")
COLUMNS = [
    "run_timestamp_utc",
    "objectId",
    "ra",
    "dec",
    "peak_jd",
    "peak_magpsf",
    "fid",
    "z_host",
    "z_standard_candle",
    "d_l_host_mpc",
    "d_l_standard_candle_mpc",
    "anomaly_score",
    "peculiar_velocity_kms",
    "tns",
    "galactic_extinction_mag",
    "distance_modulus_residual_mag",
    "significance_sigma",
]
MEASUREMENT_COLUMNS = COLUMNS + ["is_anomaly"]


def _build_row(
    alert: dict, result: AnomalyResult, peak: PeakInfo, timestamp: str
) -> dict:
    candidate = alert.get("candidate") or {}
    return {
        "run_timestamp_utc": timestamp,
        "objectId": alert.get("objectId"),
        "ra": candidate.get("ra"),
        "dec": candidate.get("dec"),
        "peak_jd": peak.peak_jd,
        "peak_magpsf": peak.peak_magpsf,
        "fid": peak.fid,
        "z_host": result.z_host,
        "z_standard_candle": result.z_standard_candle,
        "d_l_host_mpc": result.d_l_host_mpc,
        "d_l_standard_candle_mpc": result.d_l_standard_candle_mpc,
        "anomaly_score": result.anomaly_score,
        "peculiar_velocity_kms": result.peculiar_velocity_kms,
        "tns": alert.get("tns"),
        "galactic_extinction_mag": result.galactic_extinction_mag,
        "distance_modulus_residual_mag": result.distance_modulus_residual_mag,
        "significance_sigma": result.significance_sigma,
    }


def _append_rows(path: Path, columns: list[str], rows: list[dict]) -> None:
    write_header = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        if write_header:
            writer.writeheader()
        writer.writerows(rows)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def append(
    alert: dict,
    result: AnomalyResult,
    peak: PeakInfo,
    log_path: Path = LOG_PATH,
) -> None:
    _append_rows(log_path, COLUMNS, [_build_row(alert, result, peak, _now())])


def append_measurements(
    measurements: list[tuple[dict, AnomalyResult, PeakInfo]],
    path: Path = MEASUREMENTS_PATH,
) -> None:
    """Write one run's measurements, all sharing a single run timestamp."""
    if not measurements:
        return
    timestamp = _now()
    rows = [
        {**_build_row(alert, result, peak, timestamp), "is_anomaly": result.is_anomaly}
        for alert, result, peak in measurements
    ]
    _append_rows(path, MEASUREMENT_COLUMNS, rows)
