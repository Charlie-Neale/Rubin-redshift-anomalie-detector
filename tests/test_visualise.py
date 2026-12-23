"""Tests for visualise: data loading, filtering, and chart construction."""

from __future__ import annotations

import pandas as pd

from anomaly_log import MEASUREMENT_COLUMNS
from visualise import (
    build_3d_scatter,
    filter_measurements,
    generate_demo_data,
    latest_per_object,
    load_all_measurements,
    load_measurements,
)


def test_load_measurements_missing_file_returns_empty(tmp_path):
    df = load_measurements(tmp_path / "does-not-exist.csv")
    assert df.empty
    assert list(df.columns) == MEASUREMENT_COLUMNS


def test_load_measurements_empty_file_returns_empty(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text("")
    df = load_measurements(path)
    assert df.empty


def test_load_measurements_reads_csv_with_correct_dtypes(tmp_path):
    path = tmp_path / "anomalies.csv"
    generate_demo_data(n=3).to_csv(path, index=False)
    df_out = load_measurements(path)
    assert len(df_out) == 3
    assert pd.api.types.is_numeric_dtype(df_out["anomaly_score"])
    assert pd.api.types.is_datetime64_any_dtype(df_out["run_timestamp_utc"])


def test_filter_measurements_by_min_score():
    df = generate_demo_data(n=10, seed=1)
    median = df["anomaly_score"].median()
    high = filter_measurements(df, min_score=median)
    assert (high["anomaly_score"] >= median).all()
    assert len(high) <= len(df)


def test_filter_measurements_empty_input_returns_empty():
    df = pd.DataFrame(columns=MEASUREMENT_COLUMNS)
    assert filter_measurements(df, min_score=0.5).empty


def test_build_3d_scatter_empty_handles_gracefully():
    fig = build_3d_scatter(pd.DataFrame(columns=MEASUREMENT_COLUMNS))
    assert fig is not None
    assert fig.layout.title.text == "Nothing to display"


def test_build_3d_scatter_with_data():
    df = generate_demo_data(n=5)
    fig = build_3d_scatter(df)
    assert fig is not None
    assert len(fig.data) == 1
    assert fig.data[0].type == "scatter3d"
    assert len(fig.data[0].x) == 5


def test_generate_demo_data_shape():
    df = generate_demo_data(n=7)
    assert len(df) == 7
    assert "objectId" in df.columns
    assert (df["fid"] == 2).all()


def test_filter_anomalies_only():
    df = generate_demo_data(n=30)
    flagged = filter_measurements(df, anomalies_only=True)
    assert 0 < len(flagged) < len(df)
    assert flagged["is_anomaly"].all()


def test_latest_per_object_keeps_newest_run():
    df = generate_demo_data(n=2)
    df["objectId"] = "same"
    result = latest_per_object(df)
    assert len(result) == 1
    assert result["run_timestamp_utc"].iloc[0] == df["run_timestamp_utc"].max()


def test_load_all_measurements_combines_live_and_dry_runs(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert load_all_measurements().empty
    generate_demo_data(n=3).to_csv("measurements.csv", index=False)
    assert len(load_all_measurements()) == 3
    generate_demo_data(n=2).to_csv("dry_run_measurements.csv", index=False)
    assert len(load_all_measurements()) == 5
