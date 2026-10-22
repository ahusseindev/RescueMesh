"""Simulation engine: owns clock, bus, city, agents.  OWNER: Core & Architecture
READ API for UI/metrics: snapshot(), messages(), agent(), due_events().  UI must not reach into agents."""
import random
from communication.bus import MessageBus
from environment.city_graph import CityGraph
from environment.incident_generator import IncidentGenerator
from agents.incident_agent import IncidentAgent
from agents.ambulance_agent import AmbulanceAgent
from agents.hospital_agent import HospitalAgent
from agents.traffic_agent import TrafficAgent
from .metrics import Metrics


class RescueModel:
    def __init__(self, cfg):
        self.cfg = cfg
        self.time = 0
        self.rng = random.Random(cfg["seed"] + 1)       # for agent-order shuffling
        self.bus = MessageBus()
        self.bus.strict = cfg.get("strict_messages", True)
        self.city = CityGraph(cfg["nodes"], cfg["edges"], cfg["seed"])
        self.metrics = Metrics()
        self.bus.distance_fn = self._distance
        nodes = list(self.city.g.nodes)
        self.traffic = TrafficAgent("traffic_0", self)
        self.ambulances = [AmbulanceAgent(f"ambulance_{i}", self, nodes[i % len(nodes)],
                                          "ALS" if i % 2 == 0 else "BLS")
                           for i in range(cfg["ambulances"])]
        specs = [("general", "cardiac"), ("general", "burn"), ("general", "fracture")]
        self.hospitals = [HospitalAgent(f"hospital_{i}", self, nodes[-(i + 1)],
                                        capacity=cfg.get("hospital_capacity", 10),
                                        specialties=specs[i % len(specs)])
                          for i in range(cfg["hospitals"])]
        self.incidents = []
        self.generator = IncidentGenerator(nodes, cfg["incident_rate_per_step"], cfg["seed"])
        self._events = sorted(cfg.get("events", []), key=lambda e: e["t"])

    # ------------------------------------------------------------ helpers
    def _distance(self, a_id, b_id):
        la, lb = self.location_of(a_id), self.location_of(b_id)
        return 0 if la is None or lb is None else self.city.travel_time(la, lb)

    def location_of(self, agent_id):
        a = self.agent(agent_id)
        if a is None:
            return None
        if hasattr(a, "location"):
            return a.location
        if hasattr(a, "report"):
            return a.report["location"]
        return None

    def agent(self, agent_id):
        for a in self.agents():
            if a.id == agent_id:
                return a
        return None

    def agents(self):
        return [self.traffic, *self.hospitals, *self.ambulances, *self.incidents]

    def due_events(self):
        """Scenario events scheduled for the CURRENT step (TrafficAgent / failure logic consume these).
        Event schema: {"t": int, "type": "road_closure"|"ambulance_failure"|..., ...}"""
        return [e for e in self._events if e["t"] == self.time]

    def submit_report(self, report):
        """Called by the generator AND by the UI form. report = {location,type,severity,victims}"""
        inc = IncidentAgent(f"incident_{len(self.incidents)}", self, report)
        self.incidents.append(inc)
        self.metrics.on_incident_created(inc.id, self.time, report["severity"])
        return inc

    # ------------------------------------------------------------ run
    def step(self):
        self.bus.time = self.time
        report = self.generator.maybe_spawn(self.time)
        if report:
            self.submit_report(report)
        order = self.agents()
        self.rng.shuffle(order)                      # fairness: no agent always acts first
        for a in order:
            a.step()
        self.time += 1

    def run(self, steps=None):
        for _ in range(steps or self.cfg["steps"]):
            self.step()
        return self.metrics.summary(self)

    # ------------------------------------------------------------ READ API (UI)
    def snapshot(self):
        """Everything the UI needs for one frame. Plain dicts/lists only."""
        def amb(a):
            return {"id": a.id, "location": a.location, "equipment": a.equipment,
                    "status": a.state.get("status"), "task": a.state.get("task"),
                    "route": list(a.state.get("route") or []), "eta": a.state.get("eta")}
        def hosp(h):
            return {"id": h.id, "location": h.location, "capacity": h.capacity,
                    "specialties": sorted(h.specialties), **{k: h.state[k] for k in ("free", "reserved", "occupied", "congestion") if k in h.state}}
        def inc(i):
            return {"id": i.id, "location": i.report["location"], "type": i.report["type"],
                    "severity": i.report["severity"], "victims": i.report["victims"],
                    "status": i.state.get("status")}
        return {"time": self.time,
                "nodes": self.city.nodes_data(), "edges": self.city.edges_data(),
                "ambulances": [amb(a) for a in self.ambulances],
                "hospitals": [hosp(h) for h in self.hospitals],
                "incidents": [inc(i) for i in self.incidents],
                "metrics": self.metrics.summary(self)}

    def messages(self, since=0, performative=None, agent_id=None, conversation_id=None):
        """Filtered message log for the UI. `since` = first simulation step to include."""
        out = []
        for m in self.bus.log:
            if m.time < since:
                continue
            if performative and m.performative.value != performative:
                continue
            if agent_id and agent_id not in (m.sender, m.receiver):
                continue
            if conversation_id and m.conversation_id != conversation_id:
                continue
            out.append(m.to_dict())
        return out

    def explanations(self):
        return [a.explain() for a in self.agents()]
