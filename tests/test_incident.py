from agents.incident_agent import classify_severity, units_needed, required_equipment
from communication.message import Performative as P
from communication.schemas import validate_content
from tests.stubs import make_model


def test_classify_severity():
    assert classify_severity({"severity": 3, "victims": 1}) == 3
    assert classify_severity({"severity": 3, "victims": 3}) == 4     # 3+ victims -> +1
    assert classify_severity({"severity": 4, "victims": 5}) == 4     # never above 4
    assert classify_severity({}) == 1                                # missing -> 1


def test_units_needed():
    assert units_needed({"victims": 1}) == 1
    assert units_needed({"victims": 3}) == 2
    assert units_needed({"victims": 5}) == 3
    assert units_needed({"victims": 9}) == 3                         # capped at 3


def test_required_equipment():
    assert required_equipment({"severity": 2, "victims": 1}) == "BLS"
    assert required_equipment({"severity": 3, "victims": 1}) == "ALS"
    assert required_equipment({"severity": 2, "victims": 3}) == "ALS"  # 3 victims raise severity to 3


def test_cfp_matches_schema():
    m = make_model()
    inc = m.submit_report(dict(location=3, type="traffic", severity=2, victims=5))
    cfp = inc._build_cfp()
    assert validate_content(P.CALL_FOR_PROPOSALS, cfp) == []
    assert cfp["units_needed"] == 3 and cfp["required_equipment"] == "ALS" and cfp["round"] == 1