"""Explanation view. OWNER: U2"""
import pandas as pd
import streamlit as st


def _award_df(table):
    rows = []
    for r in table:
        rows.append({
            "winner": "🏆" if r.get("winner") else "",
            "sender": r.get("sender"),
            "ETA": r.get("eta"),
            "utility": r.get("utility"),
            "equipment": r.get("equipment"),
            "score": r.get("score"),
        })
    return pd.DataFrame(rows)


def _summary(table):
    winners = [r for r in table if r.get("winner")]
    if not winners:
        return None
    w = winners[0]
    etas = [r.get("eta") for r in table if r.get("eta") is not None]
    best = " (best)" if etas and w.get("eta") == min(etas) else ""
    return (f"{w.get('sender')} won: ETA {w.get('eta')}{best}, "
            f"equipment {w.get('equipment')}, score {w.get('score')}")

_HOSPITAL_PERFS = ["HOSPITAL_INFORM", "BED_REQUEST", "ACCEPT_BED",
                   "REJECT_BED", "COUNTER_OFFER", "HANDOVER"]


def _field(m, key, default=""):
    """Read a field from a dict or from a Message object."""
    if isinstance(m, dict):
        return m.get(key, default)
    return getattr(m, key, default)


def _hospital_rows(model, conversation):
    rows = []
    for m in model.messages(conversation_id=conversation):
        p = _field(m, "performative")
        perf = str(getattr(p, "value", p))
        if perf in _HOSPITAL_PERFS:
            rows.append({
                "time": _field(m, "time", 0),
                "performative": perf,
                "from": _field(m, "sender"),
                "to": _field(m, "receiver"),
                "content": str(_field(m, "content", {}))[:120],
            })
    return rows

def render(model):
    st.subheader("Why was this decision made?")

    incidents = list(model.incidents)
    if not incidents:
        st.info("No incidents yet. Submit a report or run some steps.")
        return

    ids = [inc.id for inc in incidents]
    chosen = st.selectbox("Incident", ids, key="explain_incident")
    inc = next(i for i in incidents if i.id == chosen)
    state = inc.state

    st.markdown(f"**Status:** {state.get('status', '-')}")
    last = getattr(inc, "last_decision", None)
    if last:
        st.markdown(f"**Last decision:** {last}")

    table = state.get("award_table") or []
    if table:
        s = _summary(table)
        if s:
            st.success(s)
        st.dataframe(_award_df(table), use_container_width=True,
                     hide_index=True)
    else:
        proposals = state.get("proposals") or []
        if proposals:
            st.caption("Round still open: proposals received so far")
            st.dataframe(pd.DataFrame(proposals), use_container_width=True,
                         hide_index=True)
        else:
            st.info("No proposals yet for this incident.")

    refusals = state.get("refusals") or []
    if refusals:
        with st.expander(f"Refusals ({len(refusals)})"):
            st.dataframe(pd.DataFrame(refusals), use_container_width=True,
                         hide_index=True)
    hosp = _hospital_rows(model, chosen)
    if hosp:
        st.markdown("**Hospital responses**")
        st.dataframe(pd.DataFrame(hosp), use_container_width=True,
                     hide_index=True) 
        
    with st.expander("Last decision of every agent"):
        for info in model.explanations():
            if not isinstance(info, dict):
                continue
            agent = info.get("id") or info.get("agent_id") or "agent"
            st.write(f"**{agent}**: {info.get('last_decision') or '-'}")