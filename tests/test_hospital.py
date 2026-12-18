from collections import deque
from dataclasses import dataclass
from heapq import heappop, heappush
from itertools import count
from math import ceil
from random import Random

import networkx as nx

from agents.hospital_agent import HospitalAgent


@dataclass(frozen=True)
class StubMessage:
    id: str
    time: int
    performative: str
    sender: str
    receiver: str
    conversation_id: str
    content: dict


class StubMetrics:
    def __init__(self):
        self.overloads = 0

    def on_hospital_overload(self):
        self.overloads += 1


class HospitalHarness:
    def __init__(self):
        self.time = 0
        self._ids = count(1)
        self.messages = []
        self.hospitals = {}
        self.metrics = StubMetrics()
        self.bus = self
        self.inboxes = {}

    def register(self, agent_id, agent_type):
        assert agent_type == "hospital"
        self.inboxes[agent_id] = []

    def read_inbox(self, agent_id):
        messages = self.inboxes[agent_id]
        self.inboxes[agent_id] = []
        return messages

    def add_hospital(self, agent_id, location, capacity, specialties, **settings):
        hospital = HospitalAgent(
            agent_id,
            self,
            location,
            capacity,
            specialties,
            **settings,
        )
        self.hospitals[agent_id] = hospital
        return hospital

    def send(self, message):
        message.time = self.time
        message.id = f"msg_{next(self._ids):04}"
        self.messages.append(message)
        return message

    def _incoming(self, **fields):
        message = StubMessage(id=f"msg_{next(self._ids):04}", **fields)
        self.messages.append(message)
        return message

    def deliver(self, performative, sender, receiver, conversation_id, **content):
        message = self._incoming(
            time=self.time,
            performative=performative,
            sender=sender,
            receiver=receiver,
            conversation_id=conversation_id,
            content=content,
        )
        self.inboxes[receiver].append(message)
        self.hospitals[receiver].step()
        return self.messages[-1] if self.messages[-1] is not message else None

    def advance_to(self, now):
        self.time = now
        for hospital in self.hospitals.values():
            hospital.step()

    def snapshot(self):
        return {
            "time": self.time,
            "hospitals": [h.snapshot() for h in self.hospitals.values()],
        }


def assert_capacity_invariant(hospital):
    beds = [hospital.state[key] for key in ("free", "reserved", "occupied")]
    assert min(beds) >= 0
    assert sum(beds) == hospital.capacity
    assert hospital.state["congestion"] == sum(beds[1:]) / hospital.capacity


def test_query_and_discharge():
    sim = HospitalHarness()
    hospital = sim.add_hospital("h1", 5, 2, ["general"], occupied=1)
    reply = sim.deliver("HOSPITAL_QUERY", "a1", "h1", "i1")
    assert (reply.performative, reply.sender, reply.receiver, reply.conversation_id) == (
        "HOSPITAL_INFORM",
        "h1",
        "a1",
        "i1",
    )
    assert reply.content == {
        "free_beds": 1,
        "capacity": 2,
        "specialties": ["general"],
        "congestion": 0.5,
    }
    sim.advance_to(7)
    assert hospital.occupied == 1
    sim.advance_to(8)
    assert hospital.occupied == 0
    assert hospital.free == 2
    assert {"free", "reserved", "occupied", "congestion"} <= sim.snapshot()["hospitals"][0].keys()


def test_booking_and_handover():
    sim = HospitalHarness()
    hospital = sim.add_hospital("h1", 5, 2, ["general"])
    request = {"severity": 2, "specialty": "general"}

    first = sim.deliver("BED_REQUEST", "a1", "h1", "i1", **request)
    assert first.performative == "ACCEPT_BED"
    assert first.content == {"hold_until": 10}

    sim.advance_to(1)
    repeat = sim.deliver("BED_REQUEST", "a1", "h1", "i1", **request)
    assert repeat.content == first.content and hospital.reserved == 1

    counter = sim.deliver("BED_REQUEST", "a2", "h1", "i1", **request)
    assert (counter.performative, counter.content) == ("COUNTER_OFFER", {"reason": "critical_only"})

    critical = sim.deliver("BED_REQUEST", "a2", "h1", "i1", severity=3, specialty="general")
    assert critical.performative == "ACCEPT_BED" and hospital.free == 0

    full = sim.deliver("BED_REQUEST", "a3", "h1", "i1", **request)
    assert (full.performative, full.content) == ("REJECT_BED", {"reason": "full"})

    sim.advance_to(9)
    for _ in range(2):
        sim.deliver("HANDOVER", "a1", "h1", "i1")
    assert hospital.occupied == 1 and hospital.reserved == 1

    sim.advance_to(11)
    assert hospital.free == 1 and hospital.reserved == 0
    for _ in range(2):
        sim.deliver("HANDOVER", "a2", "h1", "i1")
    assert sim.metrics.overloads == 1 and hospital.occupied == 1
    assert len(hospital.explain()) == 5 and hospital.explain()[-1] == hospital.last_decision
    assert_capacity_invariant(hospital)


def test_specialty_and_pressure():
    sim = HospitalHarness()
    hospital = sim.add_hospital("h1", 5, 4, ["general"])
    reply = sim.deliver("BED_REQUEST", "a1", "h1", "i0", severity=1, specialty="burns")
    assert (reply.performative, reply.content) == ("REJECT_BED", {"reason": "specialty"})

    boundary = sim.deliver("BED_REQUEST", "a1", "h1", "i0", severity=2, specialty="burns")
    assert boundary.performative == "ACCEPT_BED"

    rng = Random(42)
    for index in range(20):
        sim.deliver(
            "BED_REQUEST",
            f"a{rng.randrange(3)}",
            "h1",
            f"test_{index}",
            severity=rng.randint(1, 4),
            specialty=rng.choice(["general", "burns"]),
        )
        assert_capacity_invariant(hospital)


def test_s4_fallback_and_retry_no_deadlock():
    sim = HospitalHarness()
    sim.add_hospital("h1", 1, 2, ["general"], reserve_ratio=0.2, occupied=2)
    sim.add_hospital("h2", 2, 2, ["general"], reserve_ratio=0.2, occupied=0)

    graph = nx.Graph()
    graph.add_weighted_edges_from([(0, 1, 1), (0, 2, 3), (1, 2, 3)])

    cases = [
        {"id": "fallback", "reported": 0, "severity": 4, "location": 1, "specialty": "general"},
        {"id": "fill", "reported": 0, "severity": 4, "location": 0, "specialty": "general"},
        {"id": "retry", "reported": 5, "severity": 4, "location": 0, "specialty": "general"},
    ]
    events, queue = [], []
    event_ids = count()
    idle = deque(["a1", "a2"])
    delivered = {}

    def schedule(time, action, *args):
        heappush(events, (time, next(event_ids), action, args))

    def ask(ambulance, case):
        options = []
        for hospital in sim.hospitals.values():
            reply = sim.deliver("HOSPITAL_QUERY", ambulance, hospital.agent_id, case["id"])
            eta = nx.shortest_path_length(graph, case["location"], hospital.location, weight="weight")
            info = reply.content
            score = (
                0.4 * (1 - eta / 3)
                + 0.3 * (case["specialty"] in info["specialties"])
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
                case["id"],
                severity=case["severity"],
                specialty=case["specialty"],
            )
            if reply.performative == "ACCEPT_BED":
                schedule(sim.time + ceil(eta), arrive, ambulance, case, hospital_id)
                return
        schedule(sim.time + 3, ask, ambulance, case)

    def arrive(ambulance, case, hospital_id):
        before = sim.metrics.overloads
        sim.deliver("HANDOVER", ambulance, hospital_id, case["id"])
        if sim.metrics.overloads == before:
            delivered[case["id"]] = sim.time
            idle.append(ambulance)
        else:
            schedule(sim.time + 3, ask, ambulance, case)

    by_time = {}
    for case in cases:
        by_time.setdefault(case["reported"], []).append(case)

    for time in range(26):
        sim.advance_to(time)
        queue.extend(by_time.get(time, ()))
        while events and events[0][0] == time:
            _, _, action, args = heappop(events)
            action(*args)
        queue.sort(key=lambda c: (-c["severity"], c["reported"], c["id"]))
        while idle and queue:
            ask(idle.popleft(), queue.pop(0))
        for hospital in sim.hospitals.values():
            assert_capacity_invariant(hospital)

    fallback_msgs = [m for m in sim.messages if m.conversation_id == "fallback"]
    assert any(m.performative == "REJECT_BED" and m.sender == "h1" for m in fallback_msgs)
    assert any(m.performative == "ACCEPT_BED" and m.sender == "h2" for m in fallback_msgs)

    retry_msgs = [m for m in sim.messages if m.conversation_id == "retry"]
    reject_times = [m.time for m in retry_msgs if m.performative == "REJECT_BED"]
    assert len(reject_times) >= 2
    assert any(m.performative == "HOSPITAL_QUERY" and m.time == reject_times[0] + 3 for m in retry_msgs)
    assert len(delivered) == 3 and sim.metrics.overloads == 0


def test_hospital_constructor_with_named_arguments():
    sim = HospitalHarness()
    hospital = HospitalAgent(
        agent_id="h1",
        location=0,
        model=sim,
        capacity=3,
        specialties=["trauma"],
        occupied=1,
    )
    assert hospital.capacity == 3
    assert hospital.free == 2
    assert hospital.specialties == ("trauma",)


def test_hospital_lifecycle_batch():
    sim = HospitalHarness()
    hospital = sim.add_hospital("h1", 0, 1, ["trauma"])
    requests = [
        StubMessage(sender, 1, "BED_REQUEST", sender, "h1", sender,
                    {"severity": 4, "specialty": "trauma"})
        for sender in ("a1", "a2")
    ]
    sim.time = 1
    sim.inboxes["h1"].extend(requests)
    percepts = hospital.perceive()
    beliefs = hospital.reason(percepts)
    decision = hospital.decide(beliefs)
    assert hospital.free == 1 and hospital.time == 0 and not sim.messages
    hospital.act(decision)
    assert [m.performative for m in sim.messages] == ["ACCEPT_BED", "REJECT_BED"]
    assert sim.messages[1].content == {"reason": "full"}
    assert hospital.reserved == 1 and hospital.free == 0
    sim.time = 11
    hospital.step()
    assert hospital.free == 1 and hospital.reserved == 0
