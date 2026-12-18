"""Traffic Agent: changes road weights, never commands anyone.  OWNER: Environment & Traffic
weight = base * (1 + congestion(t))"""
import math
import random

from .base_agent import BaseAgent
from communication.message import Performative as P
from environment.city_graph import edge_key


class TrafficAgent(BaseAgent):
    agent_type = "traffic"

    def __init__(self, agent_id, model):
        super().__init__(agent_id, model)
        self.goal = "keep road conditions realistically dynamic"
        seed = model.cfg.get("seed", 42)
        self.rng = random.Random(seed + 7)
        self.congestion = {}
        self.closures = {}
        self.max_updates_per_step = model.cfg.get("max_updates_per_step", 5)
        self.closure_prob = model.cfg.get("closure_prob", 0.0)
        self.period = model.cfg.get("congestion_period", 20.0)

    def _active_route_edges(self):
        edges = set()
        for a in self.model.ambulances:
            route = a.state.get("route") or []
            for u, v in zip(route, route[1:]):
                edges.add(edge_key(u, v))
        return edges

    def _update_congestion(self, t):
        city = self.model.city
        wave = 0.3 + 0.3 * math.sin(2.0 * math.pi * t / self.period)
        active_edges = self._active_route_edges()
        candidates = []
        for u, v, data in city.g.edges(data=True):
            ek = edge_key(u, v)
            prev = self.congestion.get(ek, 0.0)
            delta = self.rng.uniform(-0.05, 0.05)
            new_c = max(0.0, min(2.0, 0.5 * prev + 0.5 * wave + delta))
            self.congestion[ek] = new_c
            for nb in list(city.g.neighbors(u)) + list(city.g.neighbors(v)):
                if nb not in (u, v):
                    for anchor in (u, v):
                        if city.g.has_edge(anchor, nb):
                            nek = edge_key(anchor, nb)
                            self.congestion[nek] = max(
                                0.0, min(2.0, self.congestion.get(nek, 0.0) + 0.5 * delta)
                            )
            old_w = data["weight"]
            new_w = round(data["base_time"] * (1.0 + new_c), 2)
            rel_change = abs(new_w - old_w) / max(0.01, old_w)
            priority = (1 if ek in active_edges else 0, rel_change)
            candidates.append((priority, u, v, new_w, rel_change))

        candidates.sort(key=lambda x: x[0], reverse=True)
        updates = []
        for _, u, v, new_w, rel_change in candidates[: self.max_updates_per_step]:
            city.set_weight(u, v, new_w)
            updates.append((u, v, new_w, rel_change))
        return updates

    def reason(self, percepts):
        return {
            "t": self.model.time,
            "due_events": self.model.due_events(),
            "active_edges": self._active_route_edges(),
        }

    def decide(self, beliefs):
        return beliefs

    def act(self, decision):
        t = decision["t"]
        city = self.model.city
        road_updates = []

        for ek, until in list(self.closures.items()):
            if t >= until:
                u, v = ek
                city.open_edge(u, v)
                del self.closures[ek]
                w = city.g.edges[u, v]["weight"]
                road_updates.append(([int(u), int(v)], float(w), False, int(t)))

        for ev in decision["due_events"]:
            if ev.get("type") == "road_closure":
                u, v = ev["edge"][0], ev["edge"][1]
                dur = int(ev.get("duration", 10))
                if city.close_edge(u, v):
                    until = t + dur
                    self.closures[edge_key(u, v)] = until
                    w = city.g.edges[u, v]["weight"]
                    road_updates.append(([int(u), int(v)], float(w), True, int(until)))
                    self.last_decision = f"closed edge [{u}, {v}] until {until}"
                else:
                    self.last_decision = f"rejected closure of [{u}, {v}] (disconnects graph)"
            elif ev.get("type") == "congestion" and ev.get("edge"):
                u, v = ev["edge"][0], ev["edge"][1]
                ek = edge_key(u, v)
                self.congestion[ek] = min(2.0, self.congestion.get(ek, 0.0) + 0.8)
                new_w = round(city.g.edges[u, v]["base_time"] * (1.0 + self.congestion[ek]), 2)
                city.set_weight(u, v, new_w)
                road_updates.append(([int(u), int(v)], float(new_w), False, int(t)))

        if self.closure_prob > 0 and not self.closures and self.rng.random() < self.closure_prob:
            active = list(decision["active_edges"])
            pool = active if (active and self.rng.random() < 0.5) else [edge_key(u, v) for u, v in city.g.edges()]
            if pool:
                u, v = self.rng.choice(pool)
                if city.close_edge(u, v):
                    until = t + 10
                    self.closures[edge_key(u, v)] = until
                    w = city.g.edges[u, v]["weight"]
                    road_updates.append(([int(u), int(v)], float(w), True, int(until)))

        weight_updates = self._update_congestion(t)
        for u, v, new_w, rel_change in weight_updates:
            if rel_change > 0.30 or edge_key(u, v) in decision["active_edges"]:
                road_updates.append(([int(u), int(v)], float(new_w), False, int(t)))

        sent_count = 0
        for edge_list, weight, closed, until in road_updates[: self.max_updates_per_step]:
            ek = edge_key(edge_list[0], edge_list[1])
            payload = {"edge": edge_list, "weight": weight, "closed": closed, "until": until}
            on_route_ambs = [
                a for a in self.model.ambulances
                if any(edge_key(u, v) == ek for u, v in zip(a.state.get("route") or [], (a.state.get("route") or [])[1:]))
            ]
            for a in on_route_ambs:
                if sent_count >= self.max_updates_per_step:
                    break
                self.send(P.UPDATE_ROAD, a.id, f"traffic_{t}", payload)
                sent_count += 1
            if not on_route_ambs and sent_count < self.max_updates_per_step:
                self.model.bus.broadcast(
                    sender=self.id,
                    performative=P.UPDATE_ROAD,
                    content=payload,
                    conversation_id=f"traffic_{t}",
                    receiver_type="ambulance",
                )
                sent_count += 1
