from baseline.centralized import run_baseline
from environment.incident_generator import IncidentGenerator
from simulation.model import RescueModel
from simulation.scenarios import SCENARIOS


def test_baseline_s1_deterministic():
    r1 = run_baseline(SCENARIOS["S1_low_load"])
    r2 = run_baseline(SCENARIOS["S1_low_load"])
    assert r1 == r2
    assert "avg_response_time" in r1
    assert "sla_rate" in r1
    assert "overloads" in r1


def test_s5_same_incident_stream_in_model_and_generator():
    cfg = SCENARIOS["S5_critical_shortage"]
    m = RescueModel(cfg)
    gen = IncidentGenerator(
        list(m.city.g.nodes),
        cfg["incident_rate_per_step"],
        cfg["seed"],
        severity_weights=cfg.get("severity_weights"),
        max_victims=cfg.get("max_victims", 3),
        bursts=cfg.get("bursts"),
    )
    m.run(30)
    expected = []
    for t in range(30):
        expected.extend(gen.spawn_step(t))
    assert len(m.incidents) == len(expected)
    assert [(i.report["location"], i.report["type"], i.report["victims"]) for i in m.incidents] == [
        (r["location"], r["type"], r["victims"]) for r in expected
    ]
