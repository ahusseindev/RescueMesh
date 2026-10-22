"""Stochastic incident spawner (fixed seed => reproducible).  OWNER: Environment & Traffic"""
import random


class IncidentGenerator:
    def __init__(self, nodes, rate_per_step=0.1, seed=42):
        self.rng = random.Random(seed)
        self.nodes = list(nodes)
        self.rate = rate_per_step

    def maybe_spawn(self, t):
        """Return a report dict or None.
        Report schema (shared with UI form!): {location, type, severity(1-4), victims}"""
        if self.rng.random() < self.rate:
            return dict(location=self.rng.choice(self.nodes),
                        type=self.rng.choice(["traffic", "cardiac", "burn", "fracture"]),
                        severity=self.rng.choices([1, 2, 3, 4], [4, 3, 2, 1])[0],
                        victims=self.rng.choice([1, 1, 1, 2, 3]))
        return None
