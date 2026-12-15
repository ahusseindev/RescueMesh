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
    return (f"{w.get('sender')} won: ETA {w.get('eta')}, "
            f"equipment {w.get('equipment')}, score {w.get('score')}")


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

    with st.expander("Last decision of every agent"):
        for info in model.explanations():
            if not isinstance(info, dict):
                continue
            agent = info.get("id") or info.get("agent_id") or "agent"
            st.write(f"**{agent}**: {info.get('last_decision') or '-'}")