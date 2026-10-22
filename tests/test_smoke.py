from simulation.model import RescueModel
from simulation.scenarios import SCENARIOS
from communication.message import Message, Performative
from communication import negotiation as neg

def test_model_runs():
    m = RescueModel(SCENARIOS["S1_low_load"]); out = m.run(20)
    assert "avg_response_time" in out

def test_bus_roundtrip():
    m = RescueModel(SCENARIOS["S1_low_load"])
    m.bus.send(Message(Performative.REFUSE, "ambulance_0", "traffic_0", "c1", {"reason": "busy"}))
    assert len(m.bus.read_inbox("traffic_0")) == 1

def test_utility_range():
    assert neg.award_score(0.0, 1.0) == 1.0
