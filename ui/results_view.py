"""Results dashboard. OWNER: U2"""
import glob
import os

import numpy as np
import pandas as pd
import streamlit as st

RESULTS_DIR = os.path.join("data", "results")
SCENARIOS = ["S1", "S2", "S3", "S4", "S5", "S6"]
SYSTEMS = ["RescueMesh", "Baseline"]


def _fake_results():
    """Placeholder data until X1 delivers real results. NOT real numbers."""
    rng = np.random.default_rng(0)
    rows = []
    for sc in SCENARIOS:
        for system, base in (("RescueMesh", 8), ("Baseline", 11)):
            for seed in range(1, 11):
                rows.append({
                    "scenario": sc,
                    "system": system,
                    "seed": seed,
                    "avg_response_time": max(1, rng.normal(base, 1.5)),
                    "sla_rate": float(np.clip(
                        rng.normal(0.9 if system == "RescueMesh" else 0.7, 0.05),
                        0, 1)),
                })
    return pd.DataFrame(rows)


def _load_results():
    """Return (dataframe, is_fake). Reads data/results/*.csv if present."""
    files = glob.glob(os.path.join(RESULTS_DIR, "*.csv"))
    if files:
        try:
            df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
            needed = {"scenario", "system", "avg_response_time", "sla_rate"}
            if needed.issubset(df.columns):
                return df, False
        except Exception:
            pass
    return _fake_results(), True


def _current_run(model):
    st.subheader("Current run")
    try:
        s = model.metrics.summary(model)
    except Exception as e:
        st.warning(f"Could not read metrics: {e}")
        return
    avg = s.get("avg_response_time")
    c1, c2, c3 = st.columns(3)
    c1.metric("Avg response time", "-" if avg is None else f"{avg:.1f}")
    c2.metric("Unserved", s.get("unserved", 0))
    c3.metric("Messages", s.get("messages", 0))
    c4, c5, c6 = st.columns(3)
    h = s.get("avg_time_to_hospital")
    c4.metric("Avg time to hospital", "-" if h is None else f"{h:.1f}")
    c5.metric("Replans", s.get("replans", 0))
    c6.metric("Overloads", s.get("overloads", 0))


def render(model):
    _current_run(model)
    st.divider()

    st.subheader("RescueMesh vs Baseline")
    df, is_fake = _load_results()
    if is_fake:
        st.warning("Demo data only. Real results will appear when "
                   "data/results/*.csv exists.")

    summary = (df.groupby(["scenario", "system"])[
        ["avg_response_time", "sla_rate"]].mean().round(2).reset_index())
    st.dataframe(summary, use_container_width=True, hide_index=True)

    st.markdown("**Average response time per scenario**")
    pivot = summary.pivot(index="scenario", columns="system",
                          values="avg_response_time")
    st.bar_chart(pivot, stack=False)

    st.markdown("**Critical SLA rate per scenario**")
    pivot_sla = summary.pivot(index="scenario", columns="system",
                              values="sla_rate")
    st.bar_chart(pivot_sla, stack=False)

    csv = summary.to_csv(index=False).encode("utf-8")
    st.download_button("Download summary CSV", csv,
                       file_name="results_summary.csv", mime="text/csv")