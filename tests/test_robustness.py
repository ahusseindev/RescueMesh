from simulation.model import RescueModel
from simulation.scenarios import SCENARIOS


def test_robustness_with_drop_and_delay_resolves_over_80_pct():
    """On a capacity-feasible load (6 ambulances, rate 0.05, 150 steps), >= 80% of incidents receive an ambulance and reach a hospital despite 10% drop + 1-step delay."""
    cfg = {**SCENARIOS["S1_low_load"], "ambulances": 6, "incident_rate_per_step": 0.05, "steps": 150}
    m = RescueModel(cfg)
    m.bus.drop_prob = 0.1
    m.bus.delay_steps = 1
    summary = m.run(150)
    assert isinstance(summary, dict)
    assert len(m.bus.dropped) > 0

    created = len(m.metrics.created)
    arrived = len(m.metrics.arrived)
    at_hosp = len(m.metrics.at_hospital)
    assert created > 0
    assert (arrived / created) >= 0.80
    assert (at_hosp / created) >= 0.80


def test_s2_with_drop_and_delay_preserves_invariants():
    """Standard S2 (capacity-saturated) remains invariant-clean under 10% drop + 1-step delay."""
    m = RescueModel(SCENARIOS["S2_high_load"])
    m.bus.drop_prob = 0.1
    m.bus.delay_steps = 1
    m.run(100)
    assert len(m.bus.dropped) > 0
    assert m.check_invariants() == []
