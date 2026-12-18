import networkx as nx
from simulation.model import RescueModel
from simulation.scenarios import SCENARIOS


def test_s3_closure_reopens_and_graph_connected():
    m = RescueModel(SCENARIOS["S3_road_closures"])
    m.run(30)
    assert m.city.g.edges[0, 1]["closed"] is False
    m.step()  # t=30
    assert m.city.g.edges[0, 1]["closed"] is True
    m.run(20)  # past t=50
    assert m.city.g.edges[0, 1]["closed"] is False
    assert nx.is_connected(m.city._open_view())


def test_update_road_targets_on_route_ambulance_first():
    m = RescueModel({**SCENARIOS["S1_low_load"], "incident_rate_per_step": 0.0, "ambulances": 3})
    amb = m.ambulances[0]
    edge = next(iter(m.city.g.edges()))
    amb.state["route"] = [edge[0], edge[1]]
    m.inject_event({"type": "road_closure", "edge": [edge[0], edge[1]], "duration": 5})
    m.step()
    road_msgs = [msg for msg in m.bus.log if msg.performative.value == "UPDATE_ROAD"]
    assert any(msg.receiver == amb.id and msg.content["closed"] is True for msg in road_msgs)
