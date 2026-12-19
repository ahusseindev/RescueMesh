"""Run with: python -m pytest tests/test_traffic.py -q"""
from types import SimpleNamespace
import networkx as nx
from agents.traffic_agent import TrafficAgent
from communication.bus import MessageBus
from communication.message import Performative
from environment.city_graph import CityGraph


class MiniModel:
    def __init__(self, events=(), ambulances=1, **cfg):
        self.cfg = {"seed": 42, "closure_prob": 0, **cfg}
        self.time = 0
        self.bus = MessageBus(seed=42)
        self.city = CityGraph(16, 28, 42)
        self.ambulances = []
        for i in range(ambulances):
            aid = f"ambulance_{i}"
            self.bus.register(aid, "ambulance")
            self.ambulances.append(SimpleNamespace(id=aid, state={"route": [0, 1, 2]}))
        self.events = list(events)
        self.traffic = TrafficAgent("traffic_0", self)

    def due_events(self):
        return [e for e in self.events if e["t"] == self.time]

    def step(self):
        self.bus.tick(self.time)
        self.traffic.step()
        self.time += 1


def test_weights_change_after_ten_steps():
    m = MiniModel()
    before = nx.get_edge_attributes(m.city.g, "weight")
    for _ in range(10):
        m.step()
    assert any(m.city.g.edges[e]["weight"] != w for e, w in before.items())
    assert nx.is_connected(m.city._open_view())


def test_s3_closes_at_30_and_reopens_at_50():
    m = MiniModel([{"t": 30, "type": "road_closure", "edge": [0, 1], "duration": 20}])
    for _ in range(30):
        m.step()
    assert not m.city.g.edges[0, 1]["closed"]
    m.step()
    assert m.city.g.edges[0, 1]["closed"]
    assert m.traffic.closures[(0, 1)] == 50
    assert nx.is_connected(m.city._open_view())
    for _ in range(19):
        m.step()
    assert m.city.g.edges[0, 1]["closed"]
    m.step()
    assert not m.city.g.edges[0, 1]["closed"]
    msgs = [x for x in m.bus.log if x.performative == Performative.UPDATE_ROAD
            and x.content["edge"] == [0, 1]]
    assert any(x.content["closed"] and x.content["until"] == 50 for x in msgs)
    assert any(not x.content["closed"] and x.time == 50 for x in msgs)


def test_bridge_closure_rejected():
    m = MiniModel()
    # Build an explicit bridge, keeping public CityGraph API unchanged.
    m.city.g = nx.path_graph(4)
    for u, v in m.city.g.edges():
        m.city.g.edges[u, v].update(base_time=3., weight=3., closed=False)
    m.events = [{"t": 0, "type": "road_closure", "edge": [1, 2], "duration": 20}]
    m.step()
    assert not m.city.g.edges[1, 2]["closed"]
    assert "rejected" in m.traffic.last_decision


def test_message_budget_and_schema_with_multiple_ambulances():
    m = MiniModel(ambulances=12, max_updates_per_step=5)
    m.events = [{"t": 0, "type": "road_closure", "edge": [0, 1], "duration": 20}]
    m.step()
    msgs = [x for x in m.bus.log if x.performative == Performative.UPDATE_ROAD]
    assert 1 <= len(msgs) <= 5
    assert all(isinstance(x.content["edge"], list) and
               isinstance(x.content["closed"], bool) for x in msgs)
    assert all(x.content["closed"] for x in msgs if x.content["edge"] == [0, 1])


def test_deterministic_seed():
    a, b = MiniModel(), MiniModel()
    for _ in range(10):
        a.step(); b.step()
    assert nx.get_edge_attributes(a.city.g, "weight") == nx.get_edge_attributes(b.city.g, "weight")
