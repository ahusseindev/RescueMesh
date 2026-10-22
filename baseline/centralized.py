"""Centralised baseline: nearest ambulance + nearest hospital, fixed route, no replanning.
OWNER: Experiments & Report. Must expose the SAME run(cfg)->summary dict as RescueModel."""


def run_baseline(cfg):
    raise NotImplementedError("TODO: reuse CityGraph + IncidentGenerator with the SAME seed")
