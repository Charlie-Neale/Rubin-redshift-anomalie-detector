"""Tests for nightly_runner's consumer setup (no network)."""

from __future__ import annotations

import pytest
from confluent_kafka import KafkaException

import nightly_runner
from physics_engine import compute_anomaly
from tests.fixtures.sample_alerts import ALERT_HOST_PAST_PEAK


class FakeConsumer:
    created: list["FakeConsumer"] = []

    def __init__(self, topics, config, survey, on_assign=None):
        self.group_id = config["group.id"]
        self.on_assign = on_assign
        self.closed = False
        self._consumer = self
        FakeConsumer.created.append(self)

    def list_topics(self, timeout):
        pass

    def poll(self, timeout):
        return None, None, None

    def close(self):
        self.closed = True


class FakeIssueClient:
    def __init__(self, token, repo):
        pass

    def reported_object_ids(self):
        return set()


@pytest.mark.parametrize("dry_run, group", [(True, "grp_dryrun"), (False, "grp")])
def test_dry_run_does_not_share_live_consumer_group(monkeypatch, tmp_path, dry_run, group):
    monkeypatch.chdir(tmp_path)
    for name, value in {
        "FINK_USERNAME": "user",
        "FINK_SERVERS": "localhost:1",
        "FINK_GROUP_ID": "grp",
        "GITHUB_TOKEN": "fake",
        "GITHUB_REPO": "owner/repo",
    }.items():
        monkeypatch.setenv(name, value)
    FakeConsumer.created = []
    monkeypatch.setattr(nightly_runner, "AlertConsumer", FakeConsumer)
    monkeypatch.setattr(nightly_runner, "GitHubIssueClient", FakeIssueClient)

    assert nightly_runner.main(dry_run=dry_run) == 0

    consumer = FakeConsumer.created[0]
    assert consumer.group_id == group
    assert consumer.on_assign is nightly_runner._rewind_to_beginning
    assert consumer.closed


def test_dry_run_saves_unflagged_measurements(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for name in ("FINK_USERNAME", "FINK_SERVERS", "FINK_GROUP_ID"):
        monkeypatch.setenv(name, "x")
    alerts = [ALERT_HOST_PAST_PEAK, ALERT_HOST_PAST_PEAK]

    class OneObjectConsumer(FakeConsumer):
        def poll(self, timeout):
            return ("topic", alerts.pop(), "") if alerts else (None, None, None)

    monkeypatch.setattr(nightly_runner, "AlertConsumer", OneObjectConsumer)
    monkeypatch.setattr(nightly_runner, "r_band_extinction", lambda ra, dec: 0.0)
    monkeypatch.setattr(
        nightly_runner, "compute_anomaly", lambda mag, z, dust: compute_anomaly(18.5, 0.077)
    )

    assert nightly_runner.main(dry_run=True) == 0

    lines = (tmp_path / "dry_run_measurements.csv").read_text().splitlines()
    assert len(lines) == 2  # header + one row for the one object
    assert lines[1].endswith("False")
    assert not (tmp_path / "anomalies.csv").exists()
    assert not (tmp_path / "measurements.csv").exists()


def test_unreachable_broker_fails_instead_of_looking_quiet(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for name in ("FINK_USERNAME", "FINK_SERVERS", "FINK_GROUP_ID"):
        monkeypatch.setenv(name, "x")

    class UnreachableConsumer(FakeConsumer):
        def list_topics(self, timeout):
            raise KafkaException("broker down")

    FakeConsumer.created = []
    monkeypatch.setattr(nightly_runner, "AlertConsumer", UnreachableConsumer)
    with pytest.raises(KafkaException):
        nightly_runner.main(dry_run=True)
    assert FakeConsumer.created[0].closed


def test_failed_dust_lookup_fails_the_run(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for name in ("FINK_USERNAME", "FINK_SERVERS", "FINK_GROUP_ID"):
        monkeypatch.setenv(name, "x")
    alerts = [ALERT_HOST_PAST_PEAK]

    class OneAlertConsumer(FakeConsumer):
        def poll(self, timeout):
            return ("topic", alerts.pop(), "") if alerts else (None, None, None)

    def fail(ra, dec):
        raise nightly_runner.ExtinctionLookupError("down")

    monkeypatch.setattr(nightly_runner, "AlertConsumer", OneAlertConsumer)
    monkeypatch.setattr(nightly_runner, "r_band_extinction", fail)
    assert nightly_runner.main(dry_run=True) == 1
