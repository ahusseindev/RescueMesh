"""E2 Traffic Agent: congestion, safe closures, and bounded road notifications."""
import math
import random
from .base_agent import BaseAgent
from communication.message import Performative as P
from environment.city_graph import edge_key


class TrafficAgent(BaseAgent):
    agent_type = "traffic"

    def __init__(self, agent_id, model):
        super().__init__(agent_id, model)
        cfg = model.cfg
        self.goal = "keep road conditions realistically dynamic"
        self.rng = random.Random(cfg.get("seed", 42) + 7)
        self.congestion = {}
        self.closures = {}
        self.max_updates_per_step = int(cfg.get("max_updates_per_step", 5))
        self.closure_prob = float(cfg.get("closure_prob", 0.0))
        self.period = float(cfg.get("congestion_period", 20.0))
        self.target_active_routes = float(cfg.get("target_active_routes", 0.5))
        if self.period <= 0 or self.max_updates_per_step < 0:
            raise ValueError("congestion_period must be positive; update limit nonnegative")
        if not (0 <= self.closure_prob <= 1 and 0 <= self.target_active_routes <= 1):
            raise ValueError("closure probabilities must be between 0 and 1")
        self.state.update(congestion={}, closures={}, updates_sent=0)

    def _active_route_edges(self):
        return {edge_key(u, v) for a in self.model.ambulances
                for u, v in zip(a.state.get("route") or [], (a.state.get("route") or [])[1:])}

    def _update_congestion(self, t):
        city = self.model.city
        wave = 0.3 + 0.3 * math.sin(2 * math.pi * t / self.period)
        old = dict(self.congestion)
        updated = {}
        for u, v in sorted(city.g.edges()):
            ek = edge_key(u, v)
            updated[ek] = max(0., min(2., 0.5 * old.get(ek, 0.) + 0.5 * wave
                                      + self.rng.uniform(-0.05, 0.05)))
        # Apply neighbor spillover from the same snapshot (no order-dependent cascades).
        for u, v in sorted(city.g.edges()):
            ek = edge_key(u, v)
            for node in (u, v):
                for nb in city.g.neighbors(node):
                    nk = edge_key(node, nb)
                    if nk != ek:
                        updated[nk] = max(updated[nk], min(2., updated[ek] * 0.5))
        self.congestion = updated
        candidates = []
        active = self._active_route_edges()
        for u, v, data in city.g.edges(data=True):
            ek = edge_key(u, v)
            weight = round(data["base_time"] * (1 + updated[ek]), 2)
            old_weight = data["weight"]
            change = abs(weight - old_weight) / max(0.01, old_weight)
            if weight != old_weight:
                candidates.append((ek in active, change, u, v, weight))
        candidates.sort(key=lambda x: (-int(x[0]), -x[1], x[2], x[3]))
        changes = []
        for _, change, u, v, weight in candidates[:self.max_updates_per_step]:
            city.set_weight(u, v, weight)
            changes.append((u, v, weight, change))
        return changes

    def reason(self, percepts):
        return {"t": self.now, "events": self.model.due_events(),
                "active": self._active_route_edges()}

    def decide(self, beliefs):
        return beliefs

    def act(self, decision):
        t, city = decision["t"], self.model.city
        updates = {}  # one final authoritative state per road per step

        def queue(u, v):
            ek = edge_key(u, v)
            d = city.g.edges[u, v]
            updates[ek] = {"edge": [int(ek[0]), int(ek[1])],
                           "weight": float(d["weight"]), "closed": bool(d["closed"]),
                           "until": int(self.closures.get(ek, t))}

        for ek, until in list(self.closures.items()):
            if t >= until:
                city.open_edge(*ek)
                del self.closures[ek]
                queue(*ek)
                self.last_decision = f"reopened road {list(ek)} at {t}"

        for event in decision["events"]:
            if event.get("type") == "road_closure":
                edge = event.get("edge", [])
                if len(edge) != 2 or not city.g.has_edge(*edge):
                    self.last_decision = "closure rejected: invalid edge"
                    continue
                u, v = edge
                ek = edge_key(u, v)
                duration = int(event.get("duration", 10))
                if duration <= 0 or ek in self.closures:
                    self.last_decision = "closure rejected: invalid duration or already closed"
                elif city.close_edge(u, v):
                    self.closures[ek] = t + duration
                    queue(u, v)
                    self.last_decision = f"closed edge {list(ek)} until {t + duration}"
                else:
                    self.last_decision = f"closure rejected for {list(ek)} (disconnects graph)"
            elif event.get("type") == "congestion":
                edge = event.get("edge", [])
                if len(edge) == 2 and city.g.has_edge(*edge):
                    u, v = edge
                    ek = edge_key(u, v)
                    self.congestion[ek] = min(2., self.congestion.get(ek, 0.) + 0.8)
                    city.set_weight(u, v, round(city.g.edges[u, v]["base_time"] *
                                                (1 + self.congestion[ek]), 2))
                    queue(u, v)

        if self.closure_prob > 0 and not self.closures and self.rng.random() < self.closure_prob:
            active = sorted(decision["active"])
            all_edges = sorted(edge_key(u, v) for u, v in city.g.edges())
            pool = active if active and self.rng.random() < self.target_active_routes else all_edges
            if pool:
                ek = self.rng.choice(pool)
                if city.close_edge(*ek):
                    self.closures[ek] = t + 10
                    queue(*ek)
                    self.last_decision = f"random closure {list(ek)} until {t + 10}"

        changes = self._update_congestion(t)
        for u, v, _, change in changes:
            ek = edge_key(u, v)
            if change > 0.30 or ek in decision["active"] or ek in updates:
                queue(u, v)  # preserves actual closed flag, even on weight change

        # Closure events first; route-affected recipients before other ambulances.
        ordered = sorted(updates.values(), key=lambda p: (not p["closed"],
                         edge_key(*p["edge"]) not in decision["active"], p["edge"]))
        sent = 0
        for payload in ordered:
            ek = edge_key(*payload["edge"])
            affected = [a for a in self.model.ambulances if ek in
                        {edge_key(u, v) for u, v in zip(a.state.get("route") or [],
                                                        (a.state.get("route") or [])[1:])}]
            others = [a for a in self.model.ambulances if a not in affected]
            recipients = affected + others
            for ambulance in recipients:
                if sent >= self.max_updates_per_step:
                    break
                self.send(P.UPDATE_ROAD, ambulance.id, f"traffic_{t}", dict(payload))
                sent += 1
            if sent >= self.max_updates_per_step:
                break
        self.state.update(congestion=dict(self.congestion),
                          closures={str(k): v for k, v in self.closures.items()},
                          updates_sent=sent)
