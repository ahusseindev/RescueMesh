"""Streamlit dashboard.  OWNER: UI   run: streamlit run ui/app.py"""
import sys, pathlib
sys.path.append(str(pathlib.Path(__file__).resolve().parents[1]))
import streamlit as st
from simulation.model import RescueModel
from simulation.scenarios import SCENARIOS
from ui import map_view, controls_view, log_view, explain_view, report_form, results_view
from ui.fake_data import fake_snapshot

st.set_page_config(page_title="RescueMesh", layout="wide")
st.title("RescueMesh")

name = st.sidebar.selectbox("Scenario", list(SCENARIOS))
use_fake = st.sidebar.checkbox("Use fake data (UI testing)", value=False)

if "model" not in st.session_state or st.sidebar.button("Reset"):
    st.session_state.model = RescueModel(SCENARIOS[name])
    st.session_state.history = {}
m = st.session_state.model
if st.sidebar.button("Step"):
    m.step()

controls_view.render_controls(m)

live = fake_snapshot() if use_fake else m.snapshot()

# ---- replay: keep one snapshot per time step ----
history = st.session_state.setdefault("history", {})
history[live["time"]] = live
times = sorted(history)
if len(times) > 1:
    chosen = st.sidebar.select_slider("Replay (go back in time)", options=times, value=times[-1])
else:
    chosen = times[-1]
snapshot = history[chosen]
if chosen != times[-1]:
    st.warning(f"Replay mode: showing t = {chosen} (live is t = {times[-1]})")

tab_map, tab_log, tab_explain, tab_report, tab_results = st.tabs(
    ["Map", "Log", "Explain", "Report", "Results"])

with tab_map:
    map_view.render_kpis(snapshot)
    map_view.render_map(snapshot)
    map_view.render_agents(snapshot)
with tab_log:
    log_view.render(m)
with tab_explain:
    explain_view.render(m)
with tab_report:
    report_form.render(m)
with tab_results:
    results_view.render(m)