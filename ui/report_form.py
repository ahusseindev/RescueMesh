"""Incident report form. OWNER: U2"""
import streamlit as st

# Keys of INCIDENT_SPECIALTY in environment/incident_generator.py
INCIDENT_TYPES = ["traffic", "cardiac", "burn", "fracture"]


def _node_options(model):
    """Real node ids from the city graph (networkx Graph at model.city.g)."""
    try:
        return sorted(model.city.g.nodes)
    except Exception:
        return list(range(16))


def render(model):
    st.subheader("Report an incident")

    with st.form("report_form"):
        c1, c2 = st.columns(2)
        location = c1.selectbox("Location (node)", _node_options(model))
        itype = c2.selectbox("Type", INCIDENT_TYPES)
        severity = c1.slider("Severity", min_value=1, max_value=4, value=2)
        victims = c2.number_input(
            "Victims", min_value=1, max_value=20, value=1, step=1)
        submitted = st.form_submit_button("Submit report")

    if submitted:
        report = dict(
            location=int(location),
            type=itype,
            severity=int(severity),
            victims=int(victims),
        )
        try:
            inc = model.submit_report(report)
        except Exception as e:
            st.error(f"Could not submit report: {e}")
            return
        st.success(f"Report submitted. Incident id: {inc.id}")