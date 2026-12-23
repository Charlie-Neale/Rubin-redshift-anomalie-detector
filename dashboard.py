"""Streamlit dashboard for the supernovae measured by nightly_runner.py.

Run with:
    .venv/bin/streamlit run dashboard.py

Reads measurements.csv (nightly live runs; git pull to update) and
dry_run_measurements.csv (local dry runs). Toggle
**Anomalies only** to hide supernovae that weren't flagged, or **Use demo data**
to inspect the layout with a synthetic dataset.
"""

from __future__ import annotations

import streamlit as st

from visualise import (
    build_3d_scatter,
    filter_measurements,
    generate_demo_data,
    latest_per_object,
    load_all_measurements,
)

ALL_RUNS = "All runs"

st.set_page_config(page_title="SN Ia Peculiar Velocity Anomalies", layout="wide")
st.title("SN Ia Peculiar Velocity Anomalies")
st.caption(
    "Spectroscopically confirmed Type Ia supernovae with a measured host distance "
    "(Fink / ZTF stream). Diamonds are anomalies: the standard-candle distance "
    "disagrees with the host's catalog distance by more than 3 sigma."
)

with st.sidebar:
    st.header("Source")
    demo = st.toggle("Use demo data", help="Synthetic supernovae, not real measurements.")
    df = generate_demo_data() if demo else load_all_measurements()

if df.empty:
    st.warning(
        "No measurements yet. Run `git pull` for nightly results or "
        "`nightly_runner.py --dry-run` for your own, or toggle **Use demo data** in the sidebar."
    )
    st.stop()

with st.sidebar:
    start_date = end_date = None
    if not demo:
        runs = sorted(df["run_timestamp_utc"].dropna().unique(), reverse=True)
        run = st.selectbox(
            "Run",
            [*runs, ALL_RUNS],
            format_func=lambda r: r if r == ALL_RUNS else f"{r:%Y-%m-%d %H:%M:%S} UTC",
        )
        if run == ALL_RUNS:
            first_day, last_day = runs[-1].date(), runs[0].date()
            date_range = st.date_input(
                "Date range",
                value=(first_day, last_day),
                min_value=first_day,
                max_value=last_day,
            )
            if isinstance(date_range, tuple) and len(date_range) == 2:
                start_date, end_date = date_range
        else:
            df = df[df["run_timestamp_utc"] == run]

    st.header("Filters")
    anomalies_only = st.toggle(
        "Anomalies only", help="Hide supernovae that agree with their host's distance."
    )
    score_max = float(df["anomaly_score"].max())
    min_score = st.slider("Min anomaly score", 0.0, max(score_max, 0.01), 0.0)

filtered = latest_per_object(
    filter_measurements(
        df,
        min_score=min_score,
        start_date=start_date,
        end_date=end_date,
        anomalies_only=anomalies_only,
    )
)

c1, c2, c3 = st.columns(3)
c1.metric("Supernovae shown", len(filtered))
c2.metric("Anomalies shown", int(filtered["is_anomaly"].sum()))
c3.metric(
    "Largest mismatch (sigma)",
    f"{filtered['significance_sigma'].abs().max():.1f}" if not filtered.empty else "—",
)

st.subheader("3D sky map")
if filtered.empty:
    st.info(
        "No anomalies in this selection."
        if anomalies_only
        else "No supernovae match these filters."
    )
st.plotly_chart(build_3d_scatter(filtered), width="stretch")

st.subheader("Supernovae")
st.dataframe(
    filtered[
        [
            "objectId", "is_anomaly", "significance_sigma", "tns", "ra", "dec",
            "z_host", "z_standard_candle",
            "d_l_host_mpc", "anomaly_score", "peculiar_velocity_kms",
            "galactic_extinction_mag",
            "peak_magpsf", "peak_jd", "run_timestamp_utc",
        ]
    ],
    width="stretch",
    hide_index=True,
)
