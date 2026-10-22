import pytest
from communication.message import Message, Performative as P
from communication.schemas import validate_content, SCHEMAS
from tests.stubs import make_model, fake_cfp, fake_propose


def test_every_performative_has_schema():
    assert set(SCHEMAS) == set(P)


def test_schema_validation():
    assert validate_content(P.PROPOSE, dict(eta=3, utility=0.5, equipment="ALS")) == []
    assert validate_content(P.PROPOSE, dict(eta=3)) != []                       # missing
    assert validate_content(P.UPDATE_ROAD, dict(edge=[0, 1], weight=2.0, closed=True)) == []
    assert validate_content(P.UPDATE_ROAD, dict(edge=[0, 1], weight=2.0, closed=1)) != []  # int not bool
    assert validate_content(P.REFUSE, dict(reason="busy", extra=1)) != []       # unknown field


def test_bus_strict_rejects_bad_message():
    m = make_model()
    with pytest.raises(ValueError):
        m.bus.send(Message(P.PROPOSE, "ambulance_0", "traffic_0", "c", {"eta": 1}))


def test_city_connected_and_routing():
    m = make_model()
    c = m.city
    n = list(c.g.nodes)
    assert c.travel_time(n[0], n[-1]) > 0
    u, v = next(iter(c.g.edges))
    before = c.travel_time(u, v)
    c.set_weight(u, v, 999)
    assert c.travel_time(u, v) <= before + 999
    assert 0 <= c.eta_norm(c.travel_time(n[0], n[-1])) <= 1


def test_close_edge_keeps_connected():
    m = make_model()
    c = m.city
    closed = sum(c.close_edge(u, v) for u, v in list(c.g.edges))
    import networkx as nx
    assert nx.is_connected(c._open_view())          # never disconnected
    assert closed < c.g.number_of_edges()


def test_snapshot_and_messages_api():
    m = make_model()
    fake_cfp(m, "ambulance_0")
    fake_propose(m, "ambulance_0", "incident_X", "incident_X")
    snap = m.snapshot()
    assert {"time", "nodes", "edges", "ambulances", "hospitals", "incidents", "metrics"} <= set(snap)
    assert len(m.messages(performative="PROPOSE")) == 1
    assert len(m.messages(agent_id="ambulance_0")) == 2


def test_incident_creation_and_events():
    m = make_model(events=[{"t": 0, "type": "road_closure", "edge": [0, 1], "duration": 5}])
    inc = m.submit_report(dict(location=3, type="traffic", severity=2, victims=1))
    assert inc.id == "incident_0" and m.snapshot()["incidents"][0]["severity"] == 2
    assert len(m.due_events()) == 1
    m.step()
    assert m.due_events() == []


def test_deterministic_with_seed():
    a = make_model(incident_rate_per_step=0.3).run(30)
    b = make_model(incident_rate_per_step=0.3).run(30)
    assert a == b
