from communication.message import Performative as P
from simulation.model import RescueModel
from simulation.scenarios import SCENARIOS


def test_integration_cnp_to_resolved():
    cfg = {**SCENARIOS["S1_low_load"], "incident_rate_per_step": 0.0, "ambulances": 3}
    m = RescueModel(cfg)
    inc = m.submit_report({"location": 0, "type": "traffic", "severity": 2, "victims": 1})
    m.run(120)

    accepts = [msg for msg in m.bus.log if msg.performative == P.ACCEPT_PROPOSAL]
    confirms = [msg for msg in m.bus.log if msg.performative == P.CONFIRM]
    assert len(accepts) >= 1
    assert len(confirms) >= 1
    assert inc.state["status"] == "Resolved"
