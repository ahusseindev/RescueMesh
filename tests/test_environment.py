"""Unit tests for E1 (CityGraph placement, IncidentGenerator, specialty_for, config_loader)."""
import json
from pathlib import Path
import networkx as nx
import pytest

from environment.city_graph import CityGraph
from environment.config_loader import load_scenario
from environment.incident_generator import IncidentGenerator, specialty_for


def _base_dists(city):
    return dict(nx.all_pairs_dijkstra_path_length(city.g, weight="base_time"))


def _write_cfg(path, **overrides):
    base = {
        "seed": 42,
        "nodes": 16,
        "edges": 28,
        "ambulances": 3,
        "hospitals": 2,
        "incident_rate_per_step": 0.1,
        "steps": 100,
        "events": [],
    }
    base.update(overrides)
    path.write_text(json.dumps(base), encoding="utf-8")
    return path


def test_place_hospitals_and_ambulances_distinct_and_deterministic():
    c1 = CityGraph(n_nodes=16, n_edges=28, seed=42)
    c2 = CityGraph(n_nodes=16, n_edges=28, seed=42)

    h1 = c1.place_hospitals(3)
    h2 = c2.place_hospitals(3)
    a1 = c1.place_ambulances(4)
    a2 = c2.place_ambulances(4)

    assert h1 == h2 == c1.place_hospitals(3)
    assert a1 == a2 == c1.place_ambulances(4)
    assert len(h1) == len(set(h1)) == 3
    assert len(a1) == len(set(a1)) == 4
    assert set(h1) <= set(c1.g.nodes)
    assert set(a1) <= set(c1.g.nodes)


def test_place_greedy_farthest_point_property():
    city = CityGraph(n_nodes=16, n_edges=28, seed=42)
    dists = _base_dists(city)
    placed = city.place_ambulances(4)

    # Every subsequent node must maximize the minimum base_time distance to previously placed nodes.
    for i in range(1, len(placed)):
        prev = placed[:i]
        chosen = placed[i]
        chosen_min_d = min(dists[chosen][p] for p in prev)
        best_possible = max(
            min(dists[cand][p] for p in prev)
            for cand in city.g.nodes
            if cand not in prev
        )
        assert chosen_min_d == pytest.approx(best_possible)


def test_place_disconnected_graph_safe_and_deterministic():
    city = CityGraph(n_nodes=6, n_edges=6, seed=42)
    # Build two disconnected components: {0, 1, 2} and {3, 4, 5}.
    city.g.clear_edges()
    city.g.add_edge(0, 1, base_time=2.0, weight=2.0, closed=False)
    city.g.add_edge(1, 2, base_time=2.0, weight=2.0, closed=False)
    city.g.add_edge(3, 4, base_time=3.0, weight=3.0, closed=False)
    city.g.add_edge(4, 5, base_time=3.0, weight=3.0, closed=False)

    amb = city.place_ambulances(4)
    # Starts at 0 -> unreachable component {3, 4, 5} all have inf, tie-break picks smallest (3) ->
    # next farthest in {0..5} at finite distance are 2 (d=4) and 5 (d=6), picks 5, then 2.
    assert amb == [0, 3, 5, 2]
    assert len(amb) == len(set(amb)) == 4

    hosp = city.place_hospitals(3)
    # Starts at 5 -> unreachable {0, 1, 2} picks smallest (0) ->
    # next farthest is 3 (d=6 from 5) vs 2 (d=4 from 0), so picks 3.
    assert hosp == [5, 0, 3]
    assert len(hosp) == len(set(hosp)) == 3


def test_place_edge_cases_and_invalid_k_types():
    city = CityGraph(n_nodes=9, n_edges=12, seed=7)
    assert city.place_hospitals(0) == []
    assert city.place_ambulances(0) == []

    all_nodes = city.place_ambulances(9)
    assert len(all_nodes) == 9 and set(all_nodes) == set(city.g.nodes)

    with pytest.raises(ValueError):
        city.place_hospitals(-1)
    with pytest.raises(ValueError):
        city.place_ambulances(10)

    for bad_k in (True, False, 2.0, "2", None):
        with pytest.raises(TypeError):
            city.place_hospitals(bad_k)
        with pytest.raises(TypeError):
            city.place_ambulances(bad_k)


def test_generator_same_seed_same_incidents_and_report_schema():
    nodes = list(range(16))
    g1 = IncidentGenerator(nodes, rate_per_step=0.5, seed=42)
    g2 = IncidentGenerator(nodes, rate_per_step=0.5, seed=42)

    seq1 = [g1.maybe_spawn(t) for t in range(50)]
    seq2 = [g2.maybe_spawn(t) for t in range(50)]

    assert seq1 == seq2
    reports = [r for r in seq1 if r is not None]
    assert len(reports) > 0
    for r in reports:
        assert set(r) == {"location", "type", "severity", "victims"}
        assert r["location"] in nodes
        assert 1 <= r["severity"] <= 4
        assert r["victims"] >= 1


def test_generator_different_seed_different_incidents():
    nodes = list(range(16))
    g1 = IncidentGenerator(nodes, rate_per_step=0.5, seed=42)
    g2 = IncidentGenerator(nodes, rate_per_step=0.5, seed=99)

    seq1 = [g1.maybe_spawn(t) for t in range(50)]
    seq2 = [g2.maybe_spawn(t) for t in range(50)]

    assert seq1 != seq2


def test_specialty_for_mapping():
    assert specialty_for("traffic") == "general"
    assert specialty_for("cardiac") == "cardiac"
    assert specialty_for("burn") == "burn"
    assert specialty_for("fracture") == "fracture"
    assert specialty_for("TRAFFIC") == "general"
    assert specialty_for("unknown") == "general"


def test_load_scenario_sample_and_optional_fields(tmp_path):
    sample_path = Path(__file__).resolve().parents[1] / "data" / "sample_scenario.json"
    cfg = load_scenario(sample_path)
    assert cfg["seed"] == 42
    assert cfg["nodes"] == 16
    assert cfg["edges"] == 28
    assert cfg["hospital_capacity"] == 10
    assert isinstance(cfg["events"], list)

    custom_path = _write_cfg(
        tmp_path / "valid.json",
        hospital_capacity=2,
        incident_rate_per_step=0,
        edges=0,
        ambulances=0,
        hospitals=0,
        strict_messages=False,
    )
    custom = load_scenario(custom_path)
    assert custom["hospital_capacity"] == 2
    assert custom["incident_rate_per_step"] == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"seed": True},
        {"nodes": False},
        {"nodes": 0},
        {"nodes": 16.5},
        {"edges": -1},
        {"ambulances": -1},
        {"ambulances": "3"},
        {"hospitals": -1},
        {"steps": 0},
        {"steps": 10.0},
        {"hospital_capacity": True},
        {"hospital_capacity": 0},
        {"hospital_capacity": "10"},
        {"incident_rate_per_step": True},
        {"incident_rate_per_step": -0.01},
        {"incident_rate_per_step": 1.01},
        {"incident_rate_per_step": "0.1"},
        {"events": "not_a_list"},
        {"events": {"t": 1, "type": "road_closure"}},
        {"events": None},
        {"events": [{"type": "road_closure"}]},
        {"events": [{"t": -1, "type": "road_closure"}]},
        {"events": [{"t": True, "type": "road_closure"}]},
        {"events": [{"t": 5, "type": ""}]},
        {"strict_messages": "yes"},
        {"severity_weights": [1, 2, 3]},
        {"severity_weights": [0, 0, 0, 0]},
        {"severity_weights": [1, 1, 1, True]},
        {"max_victims": 0},
        {"max_victims": True},
        {"bursts": "bad"},
        {"bursts": [[20, -1]]},
    ],
)
def test_load_scenario_rejects_invalid_types_and_values(tmp_path, overrides):
    cfg_path = _write_cfg(tmp_path / "bad.json", **overrides)
    with pytest.raises(ValueError):
        load_scenario(cfg_path)


def test_load_scenario_rejects_missing_keys_and_non_object(tmp_path):
    bad_path = tmp_path / "missing.json"
    bad_path.write_text(json.dumps({"seed": 1}), encoding="utf-8")
    with pytest.raises(ValueError, match="missing required keys"):
        load_scenario(bad_path)

    non_dict = tmp_path / "list.json"
    non_dict.write_text("[1, 2, 3]", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON object"):
        load_scenario(non_dict)


def test_generator_severity_weights_deterministic_and_dominant():
    nodes = list(range(16))
    always_crit = IncidentGenerator(nodes, rate_per_step=1.0, seed=42, severity_weights=[0, 0, 0, 1])
    assert all(always_crit.maybe_spawn(t)["severity"] == 4 for t in range(25))

    g1 = IncidentGenerator(nodes, rate_per_step=1.0, seed=42, severity_weights=[1, 1, 2, 6])
    g2 = IncidentGenerator(nodes, rate_per_step=1.0, seed=42, severity_weights=[1, 1, 2, 6])
    seq1 = [g1.maybe_spawn(t) for t in range(200)]
    seq2 = [g2.maybe_spawn(t) for t in range(200)]
    assert seq1 == seq2

    counts = {s: sum(1 for r in seq1 if r["severity"] == s) for s in (1, 2, 3, 4)}
    assert counts[4] > counts[3] and counts[4] > counts[2] and counts[4] > counts[1]

    for bad_weights in ([1, 2, 3], [0, 0, 0, 0], [1, -1, 2, 3], [1, 1, 1, True], "1234"):
        with pytest.raises(ValueError):
            IncidentGenerator(nodes, seed=42, severity_weights=bad_weights)


def test_generator_max_victims_bounds_and_validation():
    nodes = list(range(16))
    one_victim = IncidentGenerator(nodes, rate_per_step=1.0, seed=42, max_victims=1)
    assert all(one_victim.maybe_spawn(t)["victims"] == 1 for t in range(30))

    up_to_five_a = IncidentGenerator(nodes, rate_per_step=1.0, seed=42, max_victims=5)
    up_to_five_b = IncidentGenerator(nodes, rate_per_step=1.0, seed=42, max_victims=5)
    seq_a = [up_to_five_a.maybe_spawn(t) for t in range(100)]
    seq_b = [up_to_five_b.maybe_spawn(t) for t in range(100)]
    assert seq_a == seq_b
    victims_seen = {r["victims"] for r in seq_a}
    assert victims_seen <= {1, 2, 3, 4, 5}
    assert any(v > 3 for v in victims_seen)

    for bad_max in (0, -2, True, 2.5, "3"):
        with pytest.raises(ValueError):
            IncidentGenerator(nodes, seed=42, max_victims=bad_max)


def test_generator_bursts_deterministic_and_schema():
    nodes = list(range(16))
    g1 = IncidentGenerator(nodes, rate_per_step=0.0, seed=42, bursts=[(20, 5)])
    g2 = IncidentGenerator(nodes, rate_per_step=0.0, seed=42, bursts=[(20, 5)])

    assert all(g1.spawn_step(t) == [] for t in range(20))
    b1 = g1.spawn_step(20)
    assert all(g2.spawn_step(t) == [] for t in range(20))
    b2 = g2.spawn_step(20)

    assert b1 == b2
    assert len(b1) == 5
    for r in b1:
        assert set(r) == {"location", "type", "severity", "victims"}
    assert g1.spawn_step(21) == []

    combined = IncidentGenerator(nodes, rate_per_step=0.0, seed=7, bursts=[(10, 2), (10, 3)])
    assert len(combined.spawn_step(10)) == 5

    for bad_bursts in ("bad", [(20,)], [(-1, 2)], [(True, 2)], [(20, -1)], [(20, False)]):
        with pytest.raises(ValueError):
            IncidentGenerator(nodes, seed=42, bursts=bad_bursts)


def test_generator_maybe_spawn_backward_compatible_with_bursts_configured():
    nodes = list(range(16))
    g_default = IncidentGenerator(nodes, rate_per_step=0.4, seed=42)
    g_with_burst = IncidentGenerator(nodes, rate_per_step=0.4, seed=42, bursts=[(20, 5)])

    for t in range(30):
        r1 = g_default.maybe_spawn(t)
        r2 = g_with_burst.maybe_spawn(t)
        assert r1 == r2
        assert r1 is None or set(r1) == {"location", "type", "severity", "victims"}


def test_load_s2_high_load_and_s5_critical_scenarios():
    data_dir = Path(__file__).resolve().parents[1] / "data"

    s2 = load_scenario(data_dir / "s2_high_load.json")
    assert s2["incident_rate_per_step"] == 0.4
    assert s2["ambulances"] == 6
    assert s2["hospital_capacity"] == 10

    s5 = load_scenario(data_dir / "s5_critical.json")
    assert s5["ambulances"] == 2
    assert s5["incident_rate_per_step"] == 0.3
    assert s5["bursts"] == [[20, 5]]
    weights = s5["severity_weights"]
    assert weights[3] > max(weights[:3])

    gen = IncidentGenerator(
        range(s5["nodes"]),
        rate_per_step=s5["incident_rate_per_step"],
        seed=s5["seed"],
        severity_weights=s5["severity_weights"],
        bursts=s5["bursts"],
    )
    assert len(gen.spawn_step(20)) >= 5

def test_alternative_exists():
    city = CityGraph(n_nodes=16, n_edges=28, seed=42)
    u, v = next(iter(city.g.edges))
    assert city.alternative_exists(u, v, (u, v)) is True

    # اعزل u بحيث الضلع (u, v) يبقى طريقه الوحيد
    city.g.remove_edges_from(list(city.g.edges(u)))
    city.g.add_edge(u, v, base_time=2.0, weight=2.0, closed=False)
    assert city.alternative_exists(u, v, (u, v)) is False