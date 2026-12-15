import networkx as nx

from agents.ambulance_motion import MotionMixin
from planning.routing import route_edges


class FakeCity:
    def __init__(self):
        self.g = nx.Graph()
        self.g.add_edge("A", "B", weight=2)
        self.g.add_edge("B", "C", weight=3)

    def shortest_path(self, a, b):
        return nx.shortest_path(self.g, a, b, weight="weight")


class FakeMetrics:
    def __init__(self):
        self.arrived = []

    def on_ambulance_arrived(self, inc_id, t):
        self.arrived.append((inc_id, t))

    def on_replan(self):
        pass


class FakeModel:
    def __init__(self):
        self.city = FakeCity()
        self.metrics = FakeMetrics()
        self.time = 0


class Amb(MotionMixin):
    def __init__(self, loc):
        self.model = FakeModel()
        self.location = loc
        self.state = dict(status="Idle", task="inc1", patient=None, route=[], eta=None)


def test_route_edges():
    assert route_edges([1, 2, 3]) == [(1, 2), (2, 3)]
    assert route_edges([1]) == []


def test_arrival_matches_eta():
    amb = Amb("A")
    amb.start_mission("C")
    eta = amb.state["eta"]
    assert amb.state["status"] == "EnRoute"
    steps = 0
    while amb.state["status"] == "EnRoute" and steps < 50:
        amb.advance()
        steps += 1
    assert amb.state["status"] == "OnScene"
    assert amb.location == "C"
    assert abs(steps - eta) <= 1
    assert len(amb.model.metrics.arrived) == 1
    amb.advance()
    assert len(amb.model.metrics.arrived) == 1   # arrival logged once
