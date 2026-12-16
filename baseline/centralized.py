"""Centralised baseline: nearest ambulance + nearest hospital, fixed route, no replanning.
OWNER: Experiments & Report. Must expose the SAME run(cfg)->summary dict as RescueModel."""

from environment.city_graph import CityGraph
from environment.incident_generator import IncidentGenerator
from simulation.metrics import Metrics


class _BaselineBus:
    def __init__(self):
        self.log = []


class _BaselineModel:
    def __init__(self, ambulances):
        self.ambulances = ambulances
        self.bus = _BaselineBus()


class _BaselineAmbulance:
    def __init__(self, amb_id, location):
        self.id = amb_id
        self.location = location
        self.busy_until = -1
        self.state = {"status": "Idle"}


def _nearest_free_ambulance(ambulances, target_node, current_time, city):
    best_amb = None
    best_travel = None
    for amb in ambulances:
        if amb.busy_until > current_time:
            continue
        travel = city.travel_time(amb.location, target_node)
        if travel is None:
            continue
        if best_travel is None or travel < best_travel:
            best_travel = travel
            best_amb = amb
    return best_amb, best_travel


def _nearest_hospital(hospitals, from_node, city):
    best_hosp = None
    best_travel = None
    for hosp in hospitals:
        travel = city.travel_time(from_node, hosp["location"])
        if travel is None:
            continue
        if best_travel is None or travel < best_travel:
            best_travel = travel
            best_hosp = hosp
    return best_hosp, best_travel


def run_baseline(cfg):
    seed = cfg["seed"]
    city = CityGraph(cfg["nodes"], cfg["edges"], seed)
    nodes = list(city.g.nodes)
    rate_key = "incident_rate_per_step" if "incident_rate_per_step" in cfg else "incident_rate"
    generator = IncidentGenerator(nodes, cfg[rate_key], seed)
    metrics = Metrics()

    ambulances = [
        _BaselineAmbulance(f"ambulance_{i}", nodes[i % len(nodes)])
        for i in range(cfg["ambulances"])
    ]

    capacity = cfg.get("hospital_capacity", 10)
    hospitals = [
        {
            "id": f"hospital_{j}",
            "location": nodes[-(j + 1)],
            "capacity": capacity,
            "occupied": 0,
        }
        for j in range(cfg["hospitals"])
    ]

    events = sorted(cfg.get("events", []), key=lambda e: e["t"])
    dummy_model = _BaselineModel(ambulances)
    incident_count = 0

    for t in range(cfg["steps"]):
        for ev in events:
            if ev["t"] == t and ev.get("type") == "road_closure":
                edge = ev.get("edge")
                if edge and len(edge) == 2:
                    city.set_weight(edge[0], edge[1], 10.0)

        report = generator.maybe_spawn(t)
        if report:
            inc_id = f"incident_{incident_count}"
            incident_count += 1
            severity = report["severity"]
            inc_loc = report["location"]
            metrics.on_incident_created(inc_id, t, severity)

            amb, to_inc = _nearest_free_ambulance(ambulances, inc_loc, t, city)
            if amb is not None and to_inc is not None:
                arrived_t = t + max(1, int(round(to_inc)))
                metrics.on_ambulance_arrived(inc_id, arrived_t)

                hosp, to_hosp = _nearest_hospital(hospitals, inc_loc, city)
                if hosp is not None and to_hosp is not None:
                    hosp["occupied"] += 1
                    if hosp["occupied"] > hosp["capacity"]:
                        metrics.on_hospital_overload()
                    treat_time = 2 + severity
                    done_t = arrived_t + treat_time + max(1, int(round(to_hosp)))
                    metrics.on_hospital_arrival(inc_id, done_t)
                    amb.busy_until = done_t
                    amb.location = hosp["location"]

        for amb in ambulances:
            amb.state["status"] = "EnRoute" if amb.busy_until > t else "Idle"

        metrics.on_step(dummy_model)

    return metrics.summary(dummy_model)
```[cite: 16, 18, 20, 21]

---


   ```powershell
   python -c "from baseline.centralized import run_baseline; from simulation.scenarios import SCENARIOS; print(run_baseline(SCENARIOS['S1_low_load']))"
