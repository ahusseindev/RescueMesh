from tests.stubs import make_model, fake_cfp, fake_propose
from ui.log_view import _to_dataframe, apply_filters


def _df():
    m = make_model()
    fake_cfp(m, "ambulance_0", incident_id="incident_0")
    fake_cfp(m, "ambulance_1", incident_id="incident_1")
    fake_propose(m, "ambulance_0", "incident_0", "incident_0")
    return _to_dataframe(list(m.messages()))


def test_dataframe_has_all_messages():
    assert len(_df()) == 3


def test_filter_performative():
    out = apply_filters(_df(), perfs=["PROPOSE"])
    assert len(out) == 1 and out.iloc[0]["sender"] == "ambulance_0"


def test_filter_agent_matches_sender_or_receiver():
    out = apply_filters(_df(), agents=["ambulance_1"])
    assert len(out) == 1


def test_filter_conversation():
    out = apply_filters(_df(), convs=["incident_0"])
    assert len(out) == 2


def test_filter_from_step():
    assert len(apply_filters(_df(), start=999)) == 0


def test_preset_contract_net_and_hospital():
    assert len(apply_filters(_df(), preset="Contract Net")) == 3
    assert len(apply_filters(_df(), preset="Hospital")) == 0