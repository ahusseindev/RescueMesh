"""Sidebar controls. OWNER: U1"""
import time
import streamlit as st


def render_controls(model):
    st.sidebar.markdown("---")
    st.sidebar.subheader("Simulation controls")

    # ---- Run N steps + speed ----
    n = st.sidebar.number_input("Steps to run (N)", min_value=1, max_value=500, value=10)
    delay = st.sidebar.slider("Speed (delay per step, seconds)", 0.0, 1.0, 0.1, 0.05)

    if st.sidebar.button(f"Run {int(n)} steps"):
        progress = st.sidebar.progress(0)
        history = st.session_state.setdefault("history", {})
        for i in range(int(n)):
            model.step()
            snap = model.snapshot()
            history[snap["time"]] = snap
            progress.progress((i + 1) / int(n))
            if delay > 0:
                time.sleep(delay)
        st.rerun()

    # ---- Events (need model.inject_event from C1) ----
    st.sidebar.markdown("---")
    st.sidebar.subheader("Events")

    if not hasattr(model, "inject_event"):
        st.sidebar.info("Road closure / congestion will be enabled when "
                        "model.inject_event() is added by C1.")
        return

    snap = model.snapshot()
    edges = [(e["u"], e["v"]) for e in snap["edges"]]
    labels = [f"{u} - {v}" for u, v in edges]
    choice = st.sidebar.selectbox("Road (edge)", range(len(edges)),
                                  format_func=lambda i: labels[i])
    duration = st.sidebar.number_input("Duration (steps)", min_value=1, max_value=200, value=20)

    if st.sidebar.button("Close road"):
        u, v = edges[choice]
        model.inject_event({"type": "road_closure", "edge": [u, v],
                            "duration": int(duration)})
        st.rerun()

    if st.sidebar.button("Raise congestion"):
        u, v = edges[choice]
        model.inject_event({"type": "congestion", "edge": [u, v],
                            "duration": int(duration)})
        st.rerun()