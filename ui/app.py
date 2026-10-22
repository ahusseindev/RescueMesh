"""Streamlit dashboard.  OWNER: UI   run: streamlit run ui/app.py"""
import sys, pathlib
sys.path.append(str(pathlib.Path(__file__).resolve().parents[1]))
import streamlit as st
from simulation.model import RescueModel
from simulation.scenarios import SCENARIOS

st.title("RescueMesh")
name = st.sidebar.selectbox("Scenario", list(SCENARIOS))
if "model" not in st.session_state or st.sidebar.button("Reset"):
    st.session_state.model = RescueModel(SCENARIOS[name])
m = st.session_state.model
if st.sidebar.button("Step"):
    m.step()
st.write("t =", m.time)
# TODO: Live Map (Plotly) | Agents panel | Message log | Decision explanation | Report form | Results dashboard
st.dataframe(m.messages()[-50:])   # UI only uses model.snapshot()/messages()/explanations()
