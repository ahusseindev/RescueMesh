"""Inspect CFP conversation outcomes and unknown-receiver messages.  OWNER: M1"""


def format_conversation(messages, conversation_id):
    """Return formatted lines: `time sender -> receiver performative`."""
    lines = []
    for m in messages:
        if m.conversation_id == conversation_id:
            lines.append(f"{m.time} {m.sender} -> {m.receiver} {m.performative.value}")
    return lines


def check_cfp_outcomes(log, valid_agents=None):
    """Check that every CFP round ends with ACCEPT_PROPOSAL/CONFIRM or a newer CFP,
    and count messages sent to unregistered/unknown receivers."""
    by_conv = {}
    missing_receiver = 0
    known = set(valid_agents) if valid_agents is not None else None
    if known is None:
        known = {m.sender for m in log}

    for m in log:
        if m.receiver not in known:
            missing_receiver += 1
        by_conv.setdefault(m.conversation_id, []).append(m)

    unresolved_cfps = []
    for cid, msgs in by_conv.items():
        cfp_indices = [idx for idx, m in enumerate(msgs) if m.performative.value == "CALL_FOR_PROPOSALS"]
        if not cfp_indices:
            continue
        last_cfp_idx = cfp_indices[-1]
        tail_perfs = {m.performative.value for m in msgs[last_cfp_idx + 1:]}
        if not ({"ACCEPT_PROPOSAL", "CONFIRM"} & tail_perfs) and len(cfp_indices) == 1:
            unresolved_cfps.append(cid)

    return {"unresolved_cfps": unresolved_cfps, "missing_receiver": missing_receiver}
