import networkx as nx

from agents.ambulance_motion import MotionMixin
from communication.message import Performative as P
from planning.routing import route_edges


class FakeCity:
    def __init__(self):
        self.g = nx.Graph()
        for a, b, w in [("A", "B", 2), ("B", "C", 3), ("A", "D", 2), ("D", "C", 5)]:
            self.g.add_edge(a, b, weight=w, closed=False)

    def shortest_path(self, a, b):
        view = nx.subgraph_view(self.g, filter_edge=lambda u, v: not self.g.edges[u, v]["closed"])
        return nx.shortest_path(view, a, b, weight="weight")


class FakeMetrics:
    def __init__(self):
        self.arrived = []
        self.replans = 0

    def on_ambulance_arrived(self, inc_id, t):
        self.arrived.append((inc_id, t))

    def on_replan(self):
        self.replans += 1


class FakeIncident:
    id = "inc1"
    report = {"severity": 2}


class FakeModel:
    def __init__(self):
        self.city = FakeCity()
        self.metrics = FakeMetrics()
        self.incidents = [FakeIncident()]
        self.time = 0


class Amb(MotionMixin):
    def __init__(self, loc="A"):
        self.model = FakeModel()
        self.location = loc
        self.state = dict(status="Idle", task="inc1", patient=None, route=[], eta=None)
        self.sent = []
        self.chosen = 0

    def send(self, performative, receiver, conversation_id, content=None):
        self.sent.append((performative, receiver, content))

    def choose_hospital(self):
        self.chosen += 1


def run_to_scene(amb):
    steps = 0
    while amb.state["status"] == "EnRoute" and steps < 50:
        amb.advance()
        steps += 1
    return steps


def test_route_edges():
    assert route_edges([1, 2, 3]) == [(1, 2), (2, 3)]
    assert route_edges([1]) == []


def test_arrival_matches_eta():
    amb = Amb()
    amb.start_mission("C")
    eta = amb.state["eta"]
    assert amb.state["status"] == "EnRoute"
    steps = run_to_scene(amb)
    assert amb.state["status"] == "OnScene"
    assert amb.location == "C"
    assert abs(steps - eta) <= 1
    amb.advance()
    assert len(amb.model.metrics.arrived) == 1   # arrival logged once


def test_treatment_then_choose_hospital():
    amb = Amb()
    amb.start_mission("C")
    run_to_scene(amb)
    assert amb.sent[0][0] == P.STATUS_UPDATE
    assert amb.sent[0][2]["status"] == "OnScene"
    for _ in range(3):          # severity 2 + 2 = 4 steps of treatment
        amb.advance()
    assert amb.chosen == 0
    amb.advance()
    assert amb.chosen == 1
    amb.advance()
    assert amb.chosen == 1      # called only once


def test_closed_edge_changes_route_and_cooldown():
    amb = Amb()
    amb.start_mission("C")
    assert amb.state["route"] == ["A", "B", "C"]
    amb.model.city.g.edges["B", "C"]["closed"] = True
    assert amb.handle_road_update({"edge": ["B", "C"], "weight": 3, "closed": True})
    assert amb.state["route"] == ["A", "D", "C"]
    assert amb.model.metrics.replans == 1
    # road re-opens: better route exists, but cooldown (3 steps) blocks it
    amb.model.city.g.edges["B", "C"]["closed"] = False
    amb.model.time = 1
    assert not amb.handle_road_update({"edge": ["B", "C"], "weight": 3, "closed": False})
    assert amb.model.metrics.replans == 1
    amb.model.time = 5
    assert amb.handle_road_update({"edge": ["B", "C"], "weight": 3, "closed": False})
    assert amb.state["route"] == ["A", "B", "C"]
    assert amb.model.metrics.replans == 2


def test_failed_ambulance_is_silent():
    amb = Amb()
    amb.start_mission("C")
    amb.advance()
    amb.fail()
    assert amb.state["status"] == "Failed"
    assert amb.state["task"] is None
    amb.advance()
    assert amb.sent == []


def test_replanning_flag_off(monkeypatch):
    import agents.ambulance_motion as m
    amb = Amb()
    amb.start_mission("C")
    monkeypatch.setattr(m, "ENABLE_REPLANNING", False)
    amb.model.city.g.edges["B", "C"]["closed"] = True
    assert not amb.handle_road_update({"edge": ["B", "C"], "weight": 3, "closed": True})
    assert amb.model.metrics.replans == 0


def test_optional_replans_are_capped():
    amb = Amb()
    amb.start_mission("C")
    amb.model.city.g.edges["B", "C"]["closed"] = True
    assert amb.handle_road_update({"edge": ["B", "C"], "weight": 3, "closed": True})  # forced
    amb._replans = 2                       # cap reached
    amb.model.city.g.edges["B", "C"]["closed"] = False
    amb.model.time = 10
    assert not amb.handle_road_update({"edge": ["B", "C"], "weight": 3, "closed": False})
