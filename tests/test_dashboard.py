"""Tests for the Streamlit dashboard, run headlessly."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

import anomaly_log
from light_curve import PeakInfo
from physics_engine import compute_anomaly

DASHBOARD = str(Path(__file__).parent.parent / "dashboard.py")


def _run_app():
    return AppTest.from_file(DASHBOARD, default_timeout=30).run()


def _toggle(app, label):
    return next(t for t in app.sidebar.toggle if t.label == label)


def _shown(app):
    return next(m.value for m in app.metric if m.label == "Supernovae shown")


def test_missing_data_shows_warning(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    app = _run_app()
    assert not app.exception
    assert len(app.warning) == 1


def test_anomalies_toggle_hides_unflagged(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    alert = {"objectId": "ZTF1", "candidate": {"ra": 10.0, "dec": 5.0}, "tns": "SN Ia"}
    peak = PeakInfo(peak_magpsf=18.5, peak_jd=2461000.0, fid=2, n_detections_in_band=5)
    anomaly_log.append_measurements([(alert, compute_anomaly(18.5, 0.077), peak)])

    app = _run_app()
    assert not app.exception
    assert _shown(app) == "1"

    _toggle(app, "Anomalies only").set_value(True).run()
    assert not app.exception
    assert _shown(app) == "0"

    app.sidebar.selectbox[0].set_value("All runs").run()
    assert not app.exception


def test_demo_data(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    app = _run_app()
    _toggle(app, "Use demo data").set_value(True).run()
    assert not app.exception
    assert _shown(app) == "12"
