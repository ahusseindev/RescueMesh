from simulation.metrics import Metrics
from simulation.scenarios import SCENARIOS


class _DummyBus:
    def __init__(self, count):
        self.log = [object() for _ in range(count)]


class _DummyAmb:
    def __init__(self, status):
        self.state = {"status": status}


class _DummyModel:
    def __init__(self, statuses, msg_count):
        self.ambulances = [_DummyAmb(s) for s in statuses]
        self.bus = _DummyBus(msg_count)


def test_scenarios_s5_s6_defined():
    s5 = SCENARIOS["S5_critical_shortage"]
    s6 = SCENARIOS["S6_unit_failure"]

    assert s5["ambulances"] == 2
    assert len(s5["events"]) >= 1
    assert len(s6["events"]) >= 1


def test_metrics_calculations():
    m = Metrics()
    m.on_incident_created("inc_0", 1, severity=4)
    m.on_incident_created("inc_1", 2, severity=3)
    m.on_ambulance_arrived("inc_0", 6)
    m.on_ambulance_arrived("inc_1", 15)
    m.on_hospital_arrival("inc_0", 12)
    m.on_replan()
    m.on_hospital_overload()

    dummy = _DummyModel(["EnRoute", "Idle"], msg_count=10)
    m.on_step(dummy)

    summary = m.summary(dummy)
    assert summary["sla_rate"] == 0.5
    assert summary["utilization"] == 0.5
    assert summary["messages_per_incident"] == 5.0
    assert summary["unserved"] == 1
    assert summary["replans"] == 1
    assert summary["overloads"] == 1
