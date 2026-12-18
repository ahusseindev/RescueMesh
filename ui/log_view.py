"""Message log. OWNER: U2"""
import pandas as pd
import streamlit as st

# Performative -> (group name, emoji)
_GROUPS = {
    "CALL_FOR_PROPOSALS": ("Contract Net", "🤝"),
    "PROPOSE": ("Contract Net", "🤝"),
    "REFUSE": ("Contract Net", "🤝"),
    "ACCEPT_PROPOSAL": ("Contract Net", "🤝"),
    "REJECT_PROPOSAL": ("Contract Net", "🤝"),
    "CONFIRM": ("Contract Net", "🤝"),
    "CANCEL": ("Contract Net", "🤝"),
    "STATUS_UPDATE": ("Status", "📡"),
    "STATUS_BEACON": ("Status", "📡"),
    "UPDATE_ROAD": ("Road", "🛣️"),
    "HOSPITAL_QUERY": ("Hospital", "🏥"),
    "HOSPITAL_INFORM": ("Hospital", "🏥"),
    "BED_REQUEST": ("Hospital", "🏥"),
    "ACCEPT_BED": ("Hospital", "🏥"),
    "REJECT_BED": ("Hospital", "🏥"),
    "COUNTER_OFFER": ("Hospital", "🏥"),
    "HANDOVER": ("Hospital", "🏥"),
}

# Preset names, same as the group labels in _GROUPS
_PRESETS = ["All", "Contract Net", "Hospital", "Road", "Status"]

def _get(msg, key, default=""):
    """Read a field from a dict or from a Message object."""
    if isinstance(msg, dict):
        return msg.get(key, default)
    return getattr(msg, key, default)


def _perf_name(msg):
    p = _get(msg, "performative", "")
    return str(getattr(p, "value", p))


def _to_dataframe(messages):
    rows = []
    for m in messages:
        perf = _perf_name(m)
        group, emoji = _GROUPS.get(perf, ("Other", "•"))
        content = _get(m, "content", {})
        rows.append({
            "time": _get(m, "time", 0),
            "group": f"{emoji} {group}",
            "performative": perf,
            "sender": str(_get(m, "sender")),
            "receiver": str(_get(m, "receiver")),
            "conversation": str(_get(m, "conversation_id")),
            "content": str(content)[:120],
        })
    return pd.DataFrame(rows)

def apply_filters(df, preset="All", perfs=(), agents=(), convs=(), start=0):
    """Pure filtering logic (no Streamlit), so it can be unit-tested."""
    if preset != "All":
        df = df[df["group"].str.contains(preset, regex=False)]
    if perfs:
        df = df[df["performative"].isin(perfs)]
    if agents:
        df = df[df["sender"].isin(agents) | df["receiver"].isin(agents)]
    if convs:
        df = df[df["conversation"].isin(convs)]
    return df[df["time"] >= start]

def render(model):
    messages = list(model.messages())
    if not messages:
        st.info("No messages yet. Press Step or Run to start the simulation.")
        return

    df = _to_dataframe(messages)
    preset = st.radio("Preset", _PRESETS, horizontal=True, key="log_preset")
    
    # ---- filters ----
    c1, c2, c3, c4 = st.columns(4)
    perfs = c1.multiselect(
        "Performative", sorted(df["performative"].unique()), key="log_perf")
    agents_all = sorted(set(df["sender"]) | set(df["receiver"]))
    agents = c2.multiselect("Agent", agents_all, key="log_agent")
    convs = c3.multiselect(
        "Conversation", sorted(df["conversation"].unique()), key="log_conv")
    start = c4.number_input(
        "From step", min_value=0, value=0, step=1, key="log_start")

    df = apply_filters(df, preset, perfs, agents, convs, start)

    st.caption(f"Showing {len(df)} of {len(messages)} messages")
    st.dataframe(df, use_container_width=True, hide_index=True)




    st.download_button(
        "Download log CSV",
        df.to_csv(index=False).encode("utf-8"),
        file_name="message_log.csv",
        mime="text/csv",
        key="log_csv",
    )