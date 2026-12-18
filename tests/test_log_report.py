from communication.message import Message, Performative as P
from tools.log_report import check_cfp_outcomes, format_conversation


def test_check_cfp_outcomes_and_missing_receiver():
    msgs = [
        Message(P.CALL_FOR_PROPOSALS, "incident_0", "ambulance_0", "incident_0", {}, id="m1", time=0),
        Message(P.PROPOSE, "ambulance_0", "incident_0", "incident_0", {}, id="m2", time=1),
        Message(P.ACCEPT_PROPOSAL, "incident_0", "ambulance_0", "incident_0", {}, id="m3", time=2),
        Message(P.CONFIRM, "ambulance_0", "incident_0", "incident_0", {}, id="m4", time=3),
        Message(P.CALL_FOR_PROPOSALS, "incident_1", "ghost_99", "incident_1", {}, id="m5", time=4),
    ]
    res = check_cfp_outcomes(msgs, valid_agents={"incident_0", "incident_1", "ambulance_0"})
    assert res["unresolved_cfps"] == ["incident_1"]
    assert res["missing_receiver"] == 1
    assert format_conversation(msgs, "incident_0")[0] == "0 incident_0 -> ambulance_0 CALL_FOR_PROPOSALS"
