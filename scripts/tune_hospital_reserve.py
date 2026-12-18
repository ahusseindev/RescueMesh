from collections import Counter, deque
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count
from math import ceil
from random import Random
from statistics import mean

import networkx as nx

from tests.test_hospital import HospitalHarness, assert_capacity_invariant


@dataclass(frozen=True)
class Case:
    id: str
    reported: int
    severity: int
    location: int
    specialty: str = "general"


def run_hospital_scenario(scenario, ratio, cases, horizon=150):
    if scenario not in {"S4", "S5"}:
        raise ValueError("Expected S4 or S5")
    sim = HospitalHarness()
    capacity = 2 if scenario == "S4" else 5
    sim.add_hospital(
        "h1", 1, capacity, ["general"], reserve_ratio=ratio, occupied=capacity if scenario == "S4" else 3
    )
    sim.add_hospital("h2", 2, capacity, ["general"], reserve_ratio=ratio)

    graph = nx.Graph()
    graph.add_weighted_edges_from([(0, 1, 1), (0, 2, 3), (1, 2, 3)])

    events, queue = [], []
    event_ids = count()
    idle = deque(["a1", "a2"])
    delivered = {}
    samples = Counter()
    attempts = 0

    def schedule(time, action, *args):
        heappush(events, (time, next(event_ids), action, args))

    def ask(ambulance, case):
        options = []
        for hospital in sim.hospitals.values():
            reply = sim.deliver("HOSPITAL_QUERY", ambulance, hospital.agent_id, case.id)
            eta = nx.shortest_path_length(graph, case.location, hospital.location, weight="weight")
            info = reply.content
            score = (
                0.4 * (1 - eta / 3)
                + 0.3 * (case.specialty in info["specialties"])
                + 0.2 * (info["free_beds"] / info["capacity"])
                - 0.1 * info["congestion"]
            )
            options.append((-score, eta, hospital.agent_id))
        schedule(sim.time + 2, book, ambulance, case, sorted(options))

    def book(ambulance, case, options):
        for _, eta, hospital_id in options:
            reply = sim.deliver(
                "BED_REQUEST",
                ambulance,
                hospital_id,
                case.id,
                severity=case.severity,
                specialty=case.specialty,
            )
            if reply.performative == "ACCEPT_BED":
                schedule(sim.time + ceil(eta), arrive, ambulance, case, hospital_id)
                return
        schedule(sim.time + 3, ask, ambulance, case)

    def arrive(ambulance, case, hospital_id):
        nonlocal attempts
        attempts += 1
        before = sim.metrics.overloads
        sim.deliver("HANDOVER", ambulance, hospital_id, case.id)
        if sim.metrics.overloads == before:
            delivered[case.id] = sim.time
            idle.append(ambulance)
        else:
            schedule(sim.time + 3, ask, ambulance, case)

    by_time = {}
    for case in cases:
        by_time.setdefault(case.reported, []).append(case)

    for time in range(horizon + 1):
        sim.advance_to(time)
        queue.extend(by_time.get(time, ()))
        while events and events[0][0] == time:
            _, _, action, args = heappop(events)
            action(*args)
        queue.sort(key=lambda c: (-c.severity, c.reported, c.id))
        while idle and queue:
            ask(idle.popleft(), queue.pop(0))
        for hospital in sim.hospitals.values():
            assert_capacity_invariant(hospital)
            samples[hospital.agent_id] += hospital.occupied / hospital.capacity

    critical = [case for case in cases if case.severity >= 3]
    on_time = sum(case.id in delivered and delivered[case.id] - case.reported <= 8 for case in critical)
    return {
        "delivered": delivered,
        "unserved": len(cases) - len(delivered),
        "overload_rate": sim.metrics.overloads / attempts if attempts else 0.0,
        "critical_sla": on_time / len(critical) if critical else None,
        "utilization": {name: total / (horizon + 1) for name, total in samples.items()},
    }


def make_cases(scenario, seed):
    rng = Random(seed)
    reports = []
    for time in range(65):
        if rng.random() < (0.45 if scenario == "S4" else 0.30):
            weights = [4, 4, 2, 1] if scenario == "S4" else [2, 2, 3, 5]
            severity = rng.choices([1, 2, 3, 4], weights=weights)[0]
            reports.append((time, severity, rng.choice([0, 1, 2])))
        if scenario == "S5" and time == 20:
            reports.extend((time, 4, rng.choice([0, 1, 2])) for _ in range(5))
    return [Case(f"case_{index:03}", *report) for index, report in enumerate(reports)]


if __name__ == "__main__":
    seeds = range(1, 31)
    print("Scenario  Reserve  Overload   Critical SLA   H1 occupied   H2 occupied  Mean unserved")
    for scenario in ("S4", "S5"):
        case_sets = [make_cases(scenario, seed) for seed in seeds]
        for ratio in (0, 0.2, 0.4):
            runs = [run_hospital_scenario(scenario, ratio, cases) for cases in case_sets]
            overload = mean(r["overload_rate"] for r in runs)
            sla = mean(r["critical_sla"] for r in runs if r["critical_sla"] is not None)
            h1 = mean(r["utilization"]["h1"] for r in runs)
            h2 = mean(r["utilization"]["h2"] for r in runs)
            unserved = mean(r["unserved"] for r in runs)
            print(
                f"{scenario:>8}  {ratio:>7.0%}  {overload:>8.1%}  {sla:>13.1%}  "
                f"{h1:>12.1%}  {h2:>12.1%}  {unserved:>13.2f}"
            )