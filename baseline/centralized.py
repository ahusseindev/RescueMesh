"""Centralised baseline: nearest ambulance + nearest hospital, fixed route, no replanning.
OWNER: Experiments & Report. Must expose the SAME run(cfg)->summary dict as RescueModel."""
import math
import random
from environment.city_graph import CityGraph, edge_key
from environment.incident_generator import IncidentGenerator


def run_baseline(cfg):
    """Run centralized nearest-unit baseline with the same CityGraph, IncidentGenerator,
    dynamic traffic congestion, and simulation horizon as RescueModel."""
    city = CityGraph(cfg["nodes"], cfg["edges"], cfg["seed"])
    nodes = list(city.g.nodes)
    amb_nodes = [nodes[i % len(nodes)] for i in range(cfg["ambulances"])]
    hosp_nodes = [nodes[-(j + 1)] for j in range(cfg["hospitals"])]
    hosp_cap = cfg.get("hospital_capacity", 10)
    hosp_occ = [0 for _ in hosp_nodes]

    rate_key = "incident_rate_per_step" if "incident_rate_per_step" in cfg else "incident_rate"
    gen = IncidentGenerator(
        nodes,
        cfg[rate_key],
        cfg["seed"],
        severity_weights=cfg.get("severity_weights"),
        max_victims=cfg.get("max_victims", 3),
        bursts=cfg.get("bursts"),
    )

    rng = random.Random(cfg["seed"] + 7)
    congestion = {}
    period = cfg.get("congestion_period", 20.0)
    max_updates = cfg.get("max_updates_per_step", 5)

    events = cfg.get("events", [])
    closed_edges = {}
    failed_ambs = set()
    amb_free_at = [0 for _ in amb_nodes]
    amb_loc = list(amb_nodes)

    created, arrived, at_hospital, severity = {}, {}, {}, {}
    pending = []
    overloads = 0
    busy_steps = 0
    total_amb_steps = 0
    inc_counter = 0
    steps = cfg["steps"]

    def _update_traffic(t):
        wave = 0.3 + 0.3 * math.sin(2.0 * math.pi * t / period)
        candidates = []
        for u, v, data in city.g.edges(data=True):
            ek = edge_key(u, v)
            prev = congestion.get(ek, 0.0)
            delta = rng.uniform(-0.05, 0.05)
            new_c = max(0.0, min(2.0, 0.5 * prev + 0.5 * wave + delta))
            congestion[ek] = new_c
            old_w = data["weight"]
            new_w = round(data["base_time"] * (1.0 + new_c), 2)
            rel = abs(new_w - old_w) / max(0.01, old_w)
            candidates.append((rel, u, v, new_w))
        candidates.sort(key=lambda x: x[0], reverse=True)
        for _, u, v, new_w in candidates[:max_updates]:
            city.set_weight(u, v, new_w)

    def _dispatch(inc_id, report, t):
        nonlocal overloads
        idle = [i for i in range(len(amb_nodes)) if i not in failed_ambs and amb_free_at[i] <= t]
        if not idle:
            return False
        best_i = min(idle, key=lambda i: city.travel_time(amb_loc[i], report["location"]))
        path = city.shortest_path(amb_loc[best_i], report["location"])
        tt = city.path_time(path)
        if any(edge_key(u, v) in closed_edges for u, v in zip(path, path[1:])):
            tt += 10
        arr_t = t + max(1, round(tt))
        if arr_t < steps:
            arrived[inc_id] = arr_t

        best_h = min(range(len(hosp_nodes)), key=lambda h: city.travel_time(report["location"], hosp_nodes[h]))
        h_tt = city.travel_time(report["location"], hosp_nodes[best_h])
        hosp_arr_t = arr_t + 2 + report["severity"] + max(1, round(h_tt))
        if hosp_arr_t < steps:
            at_hospital[inc_id] = hosp_arr_t
            if hosp_occ[best_h] >= hosp_cap:
                overloads += 1
            hosp_occ[best_h] += 1
        amb_free_at[best_i] = hosp_arr_t
        amb_loc[best_i] = hosp_nodes[best_h]
        return True

    for t in range(steps):
        for ev in events:
            if ev["t"] == t:
                if ev["type"] == "road_closure":
                    u, v = ev["edge"]
                    closed_edges[edge_key(u, v)] = t + ev.get("duration", 10)
                elif ev["type"] == "ambulance_failure":
                    aid = ev.get("ambulance_id", "")
                    if aid.startswith("ambulance_"):
                        failed_ambs.add(int(aid.split("_")[1]))

        for ek in [k for k, until in closed_edges.items() if t >= until]:
            del closed_edges[ek]

        _update_traffic(t)

        for idx in range(len(amb_nodes)):
            total_amb_steps += 1
            if idx not in failed_ambs and amb_free_at[idx] > t:
                busy_steps += 1

        reports = gen.spawn_step(t) if hasattr(gen, "spawn_step") else ([r] if (r := gen.maybe_spawn(t)) else [])
        for report in reports:
            inc_id = f"incident_{inc_counter}"
            inc_counter += 1
            created[inc_id] = t
            severity[inc_id] = report["severity"]
            pending.append((inc_id, report))

        still_pending = []
        for inc_id, rep in pending:
            if not _dispatch(inc_id, rep, t):
                still_pending.append((inc_id, rep))
        pending = still_pending

    resp = [arrived[i] - created[i] for i in arrived]
    h2h = [at_hospital[i] - created[i] for i in at_hospital]
    avg = lambda xs: round(sum(xs) / len(xs), 3) if xs else None
    crit = [i for i, s in severity.items() if s >= 3]
    crit_met = sum(1 for i in crit if i in arrived and (arrived[i] - created[i]) <= 8)
    sla = round(crit_met / len(crit), 4) if crit else 1.0
    unserved = len(created) - len(at_hospital)

    return {
        "avg_response_time": avg(resp),
        "avg_time_to_hospital": avg(h2h),
        "sla_rate": sla,
        "critical_sla": sla,
        "utilization": round(busy_steps / max(1, total_amb_steps), 4),
        "hospital_overload_rate": round(overloads / max(1, len(at_hospital)), 4),
        "unserved": unserved,
        "unserved_incidents": unserved,
        "replans": 0,
        "replanning_count": 0,
        "overloads": overloads,
        "messages": 0,
        "messages_per_incident": 0.0,
    }
