import pytest
from simulation.model import RescueModel
from simulation.scenarios import SCENARIOS


@pytest.mark.parametrize("name", list(SCENARIOS.keys()))
def test_integration_all_scenarios_150_steps_invariants(name):
    m = RescueModel(SCENARIOS[name])
    m.run(150)
    assert m.check_invariants() == []
