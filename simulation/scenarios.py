"""Scenario configs S1..S6.  OWNER: Experiments & Report"""
BASE = dict(seed=42, nodes=16, edges=28, hospital_capacity=10, ambulances=3, hospitals=2,
            incident_rate_per_step=0.1, steps=100, events=[])

SCENARIOS = {
    "S1_low_load":        {**BASE, "incident_rate_per_step": 0.03},
    "S2_high_load":       {**BASE, "incident_rate_per_step": 0.4, "ambulances": 6},
    "S3_road_closures":   {**BASE, "events": [{"t": 30, "type": "road_closure", "edge": [0, 1], "duration": 20}]},
    "S4_hospital_full":   {**BASE, "hospital_capacity": 2},
    "S5_critical_shortage": {
        **BASE,
        "ambulances": 2,
        "incident_rate_per_step": 0.39,
        "severity_weights": [1, 1, 2, 6],
        "bursts": [[20, 5]],
        "steps": 150,
        "events": [{"t": 30, "type": "ambulance_failure", "ambulance_id": "ambulance_0"}],
    },
    "S6_unit_failure": {
        **BASE,
        "steps": 150,
        "events": [
            {"t": 30, "type": "ambulance_failure", "ambulance_id": "ambulance_0"},
            {"t": 50, "type": "road_closure", "edge": [1, 2], "duration": 25},
        ],
    },
}
