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
        if now < self.time:
            raise ValueError("simulation time cannot move backwards")
        self.time = now

        # 1. تحرير الحجوزات المؤقتة المنتهية قبل معالجة رسائل الخطوة الحالية
        for key, hold_until in list(self._reservations.items()):
            if now >= hold_until:
                del self._reservations[key]
                self._record(f"Released expired booking for {key[0]} / {key[1]}")

        # 2. تفريغ الأسرّة الدورية
        if now >= self._next_discharge:
            intervals = 1 + (now - self._next_discharge) // self.discharge_interval
            discharged = min(intervals, self.occupied)
            self._occupied -= discharged
            self._next_discharge += intervals * self.discharge_interval
            if discharged:
                self._record(f"Discharged {discharged} patient(s)")

        self._update_state()

        # 3. معالجة الرسائل الواردة
        for msg in inbox:
            if msg.receiver != self.agent_id:
                continue
            if msg.performative == "HOSPITAL_QUERY":
                self._reply(
                    msg,
                    "HOSPITAL_INFORM",
                    free_beds=self.free,
                    capacity=self.capacity,
                    specialties=list(self.specialties),
                    congestion=self.congestion,
                )
            elif msg.performative == "BED_REQUEST":
                self._handle_bed_request(msg)
            elif msg.performative == "HANDOVER":
                self._handle_handover(msg)

    def _reply(self, msg, performative, **content):
        self.send(
            performative=performative,
            sender=self.agent_id,
            receiver=msg.sender,
            conversation_id=msg.conversation_id,
            content=content,
            time=self.time,
        )

    def _handle_bed_request(self, msg):
        key = (msg.sender, msg.conversation_id)
        if key in self._reservations:
            self._reply(msg, "ACCEPT_BED", hold_until=self._reservations[key])
            return

        if key in self._admitted:
            return

        severity = msg.content["severity"]
        specialty = msg.content["specialty"]
        if type(severity) is not int or not 1 <= severity <= 4:
            raise ValueError("severity must be an integer from 1 to 4")

        match = specialty in self.specialties
        score = 0.5 * match + 0.3 * (self.free / self.capacity) + 0.2 * (severity / 4)

        if self.free == 0:
            reply, content = "REJECT_BED", {"reason": "full"}
        elif score < self.ACCEPT_THRESHOLD:
            reply, content = "REJECT_BED", {"reason": "specialty"}
        elif severity < 3 and self.free <= self.protected_beds:
            reply, content = "COUNTER_OFFER", {"reason": "critical_only"}
        else:
            hold_until = self.time + self.HOLD_STEPS
            self._reservations[key] = hold_until
            self._unreserved_handovers.discard(key)
            reply, content = "ACCEPT_BED", {"hold_until": hold_until}

        self._update_state()
        self._record(
            f"{reply} {msg.sender} / {msg.conversation_id} (score={score:.2f}, {content})"
        )
        self._reply(msg, reply, **content)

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