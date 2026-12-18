import pytest
from simulation.model import RescueModel, validate_cfg
from simulation.scenarios import SCENARIOS


def test_validate_cfg_missing_keys():
    with pytest.raises(ValueError) as exc:
        validate_cfg({"seed": 1})
    assert "nodes" in str(exc.value)


def test_reset_determinism_and_active_incidents():
    m1 = RescueModel(SCENARIOS["S1_low_load"])
    s1 = m1.run(25)
    m1.reset()
    assert m1.time == 0
    s2 = m1.run(25)
    assert s1 == s2

    inc = m1.submit_report({"location": 0, "type": "traffic", "severity": 2, "victims": 1})
    assert inc in m1.active_incidents()
    inc.state["status"] = "Resolved"
    assert inc not in m1.active_incidents()


def test_check_invariants_catches_violations():
    m = RescueModel(SCENARIOS["S1_low_load"])
    assert m.check_invariants() == []
    m.hospitals[0].state["free"] += 1
    assert len(m.check_invariants()) == 1
