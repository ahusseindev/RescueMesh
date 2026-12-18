from collections import deque

from agents.base_agent import BaseAgent


class HospitalAgent(BaseAgent):
    ACCEPT_THRESHOLD = 0.4
    HOLD_STEPS = 10

    def __init__(
        self,
        agent_id,
        location,
        capacity,
        specialties,
        send,
        metrics,
        discharge_interval=8,
        reserve_ratio=0.2,
        occupied=0,
        start_time=0,
    ):
        # ملاحظة عند الدمج: تأكد من تمرير معاملات BaseAgent المطلوبة في repo الفريق
        # مثل: super().__init__(agent_id=agent_id, ...)
        if type(capacity) is not int or capacity < 1:
            raise ValueError("capacity must be a positive integer")
        if type(occupied) is not int or not 0 <= occupied <= capacity:
            raise ValueError("occupied must be between zero and capacity")
        if type(discharge_interval) is not int or discharge_interval < 1:
            raise ValueError("discharge_interval must be a positive integer")
        if not 0 <= reserve_ratio <= 1:
            raise ValueError("reserve_ratio must be between zero and one")

        self.agent_id = agent_id
        self.location = location
        self.capacity = capacity
        self.specialties = tuple(sorted(set(specialties)))
        self.send = send
        self.metrics = metrics
        self.discharge_interval = discharge_interval
        self.protected_beds = max(1, round(reserve_ratio * capacity)) if reserve_ratio else 0
        self.time = start_time
        self._next_discharge = start_time + discharge_interval
        self._occupied = occupied
        self._reservations = {}
        self._admitted = set()
        self._unreserved_handovers = set()
        self._decisions = deque(maxlen=5)
        self.last_decision = "Ready to receive requests"
        self.state = {}
        self._update_state()

    @property
    def reserved(self):
        return len(self._reservations)

    @property
    def occupied(self):
        return self._occupied

    @property
    def free(self):
        return self.capacity - self.occupied - self.reserved

    @property
    def congestion(self):
        return (self.reserved + self.occupied) / self.capacity

    def _update_state(self):
        self.state.update(
            free=self.free,
            reserved=self.reserved,
            occupied=self.occupied,
            congestion=self.congestion,
        )

    def snapshot(self):
        return dict(
            self.state,
            id=self.agent_id,
            location=self.location,
            capacity=self.capacity,
            specialties=list(self.specialties),
            last_decision=self.last_decision,
        )

    def explain(self):
        return list(self._decisions)

    def _record(self, decision):
        self.last_decision = f"t={self.time} | {decision}"
        self._decisions.append(self.last_decision)

    def step(self, now, inbox=()):
        percepts = self.perceive(now, inbox)
        beliefs = self.reason(percepts, self.state)
        self.act(self.decide(beliefs))

    def perceive(self, environment, inbox=()):
        """Accept a tick or an environment exposing time."""
        if isinstance(environment, dict):
            now = environment["time"]
        else:
            now = getattr(environment, "time", environment)
        if now < self.time:
            raise ValueError("simulation time cannot move backwards")
        return now, tuple(msg for msg in inbox if msg.receiver == self.agent_id)

    def reason(self, percepts, state):
        now, messages = percepts
        expired = [key for key, until in self._reservations.items() if now >= until]
        intervals = max(0, 1 + (now - self._next_discharge) // self.discharge_interval)
        discharged = min(intervals, state["occupied"])
        return dict(now=now, messages=messages, expired=expired,
                    next_discharge=self._next_discharge + intervals * self.discharge_interval,
                    discharged=discharged, free=state["free"] + len(expired) + discharged)

    def decide(self, beliefs, goals=None, prefs=None):
        """Plan in inbox order using the hospital's configured admission policy."""
        free = beliefs["free"]
        holds = self._reservations.copy()
        for key in beliefs["expired"]:
            del holds[key]
        admitted = set()
        actions = []
        for msg in beliefs["messages"]:
            key = (msg.sender, msg.conversation_id)
            if msg.performative == "HOSPITAL_QUERY":
                actions.append((msg, "HOSPITAL_INFORM", {}, None))
            elif msg.performative == "HANDOVER":
                if key in holds:
                    del holds[key]
                    admitted.add(key)
                actions.append((msg, "HANDOVER", {}, None))
            elif msg.performative == "BED_REQUEST":
                if key in self._admitted or key in admitted:
                    continue
                if key in holds:
                    actions.append((msg, "ACCEPT_BED", {"hold_until": holds[key]}, None))
                    continue
                reply, content, score = self._decide_bed(msg, free, beliefs["now"])
                if reply == "ACCEPT_BED":
                    holds[key] = content["hold_until"]
                    free -= 1
                actions.append((msg, reply, content, score))
        return beliefs, actions

    def _decide_bed(self, msg, free, now):
        severity = msg.content["severity"]
        specialty = msg.content["specialty"]
        if type(severity) is not int or not 1 <= severity <= 4:
            raise ValueError("severity must be an integer from 1 to 4")

        match = specialty in self.specialties
        score = 0.5 * match + 0.3 * (free / self.capacity) + 0.2 * (severity / 4)

        if free == 0:
            reply, content = "REJECT_BED", {"reason": "full"}
        elif score < self.ACCEPT_THRESHOLD:
            reply, content = "REJECT_BED", {"reason": "specialty"}
        elif severity < 3 and free <= self.protected_beds:
            reply, content = "COUNTER_OFFER", {"reason": "critical_only"}
        else:
            hold_until = now + self.HOLD_STEPS
            reply, content = "ACCEPT_BED", {"hold_until": hold_until}
        return reply, content, score

    def act(self, decision):
        beliefs, actions = decision
        self.time = beliefs["now"]
        for key in beliefs["expired"]:
            del self._reservations[key]
            self._record(f"Released expired booking for {key[0]} / {key[1]}")
        self._next_discharge = beliefs["next_discharge"]
        discharged = beliefs["discharged"]
        if discharged:
            self._occupied -= discharged
            self._record(f"Discharged {discharged} patient(s)")
        self._update_state()

        for msg, reply, content, score in actions:
            if reply == "HANDOVER":
                self._handle_handover(msg)
                continue
            if reply == "HOSPITAL_INFORM":
                content = dict(free_beds=self.free, capacity=self.capacity,
                               specialties=list(self.specialties), congestion=self.congestion)
            elif score is not None:
                if reply == "ACCEPT_BED":
                    key = (msg.sender, msg.conversation_id)
                    self._reservations[key] = content["hold_until"]
                    self._unreserved_handovers.discard(key)
                    self._update_state()
                self._record(
                    f"{reply} {msg.sender} / {msg.conversation_id} (score={score:.2f}, {content})"
                )
            self._reply(msg, reply, **content)

    def _reply(self, msg, performative, **content):
        self.send(
            performative=performative,
            sender=self.agent_id,
            receiver=msg.sender,
            conversation_id=msg.conversation_id,
            content=content,
            time=self.time,
        )

    def _handle_handover(self, msg):
        key = (msg.sender, msg.conversation_id)
        if key in self._admitted or key in self._unreserved_handovers:
            return

        if key not in self._reservations:
            self._unreserved_handovers.add(key)
            self.metrics.on_hospital_overload()
            self._record(f"Unreserved handover by {msg.sender} / {msg.conversation_id}")
            return

        del self._reservations[key]
        self._admitted.add(key)
        self._occupied += 1
        self._update_state()
        self._record(f"Admitted patient from {msg.sender} / {msg.conversation_id}")