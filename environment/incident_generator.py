"""Stochastic incident spawner (fixed seed => reproducible).  OWNER: Environment & Traffic"""
import math
import random

INCIDENT_SPECIALTY = {
    "traffic": "general",
    "cardiac": "cardiac",
    "burn": "burn",
    "fracture": "fracture",
}

DEFAULT_SEVERITY_WEIGHTS = (4, 3, 2, 1)


def specialty_for(incident_type):
    """Map an incident type to the matching hospital specialty."""
    return INCIDENT_SPECIALTY.get(str(incident_type).lower(), "general")


def validate_severity_weights(weights):
    """Validate and normalize a 4-element severity weight sequence for severities 1..4."""
    if not isinstance(weights, (list, tuple)) or len(weights) != 4:
        raise ValueError("severity_weights must be a sequence of 4 weights for severities 1..4")
    out = []
    for w in weights:
        if isinstance(w, bool) or not isinstance(w, (int, float)) or not math.isfinite(w) or w < 0:
            raise ValueError(f"severity_weights entries must be finite non-negative numbers, got {w!r}")
        out.append(w)
    if sum(out) <= 0:
        raise ValueError("severity_weights must have a positive sum")
    return out


def validate_max_victims(max_victims):
    """Validate max_victims as a positive integer (excluding bool)."""
    if isinstance(max_victims, bool) or not isinstance(max_victims, int) or max_victims < 1:
        raise ValueError(f"max_victims must be an int >= 1, got {max_victims!r}")
    return max_victims


def validate_bursts(bursts):
    """Validate bursts=[(t, n)] and aggregate into {t: count}."""
    if not isinstance(bursts, (list, tuple)):
        raise ValueError(f"bursts must be a list or tuple of (t, n) pairs, got {type(bursts).__name__}")
    burst_map = {}
    for entry in bursts:
        if not isinstance(entry, (list, tuple)) or len(entry) != 2:
            raise ValueError(f"Each burst entry must be a (t, n) pair, got {entry!r}")
        t, n = entry
        if isinstance(t, bool) or not isinstance(t, int) or t < 0:
            raise ValueError(f"Burst step t must be an int >= 0, got {t!r}")
        if isinstance(n, bool) or not isinstance(n, int) or n < 0:
            raise ValueError(f"Burst count n must be an int >= 0, got {n!r}")
        burst_map[t] = burst_map.get(t, 0) + n
    return burst_map


class IncidentGenerator:
    def __init__(
        self,
        nodes,
        rate_per_step=0.1,
        seed=42,
        severity_weights=None,
        max_victims=3,
        bursts=None,
    ):
        self.rng = random.Random(seed)
        self.nodes = list(nodes)
        self.rate = rate_per_step
        self.severity_weights = (
            list(DEFAULT_SEVERITY_WEIGHTS)
            if severity_weights is None
            else validate_severity_weights(severity_weights)
        )
        self.max_victims = validate_max_victims(max_victims)
        self._victim_pool = [1, 1] + list(range(1, self.max_victims + 1))
        self.bursts = {} if bursts is None else validate_bursts(bursts)

    def _make_report(self):
        return dict(
            location=self.rng.choice(self.nodes),
            type=self.rng.choice(["traffic", "cardiac", "burn", "fracture"]),
            severity=self.rng.choices([1, 2, 3, 4], self.severity_weights)[0],
            victims=self.rng.choice(self._victim_pool),
        )

    def maybe_spawn(self, t):
        """Return a report dict or None (backward-compatible single-spawn API).
        Report schema (shared with UI form!): {location, type, severity(1-4), victims}"""
        if self.rng.random() < self.rate:
            return self._make_report()
        return None

    def spawn_step(self, t):
        """Return all incident reports for step t (stochastic spawn + any scheduled burst)."""
        reports = []
        stochastic = self.maybe_spawn(t)
        if stochastic is not None:
            reports.append(stochastic)
        for _ in range(self.bursts.get(t, 0)):
            reports.append(self._make_report())
        return reports
