import pytest
from simulation.model import RescueModel
from simulation.scenarios import SCENARIOS


@pytest.mark.parametrize("name", list(SCENARIOS.keys()))
@pytest.mark.parametrize("seed", list(range(1, 11)))
def test_integration_all_scenarios_150_steps_invariants(name, seed):
    cfg = {**SCENARIOS[name], "seed": seed}
    m = RescueModel(cfg)
    m.run(150)
    assert m.check_invariants() == []
