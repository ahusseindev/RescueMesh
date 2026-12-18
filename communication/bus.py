"""Message Bus: transports messages ONLY. No decision logic here.  OWNER: Communication & Negotiation

v2 (Phase 1+2 of the M1 task list):
  * drop_prob  : seeded message loss  -> lost messages land in ``dropped`` and are NOT delivered
  * delay_steps: delayed delivery       -> messages wait in ``_pending`` until ``tick(time)`` reaches them
"""
import random
from collections import defaultdict
from typing import Callable, Dict, List, Optional, Tuple
from .message import Message, Performative
from .schemas import validate_content


class MessageBus:
    def __init__(self, seed: int = 0):
        self.time = 0
        self._counter = 0
        self._mailboxes: Dict[str, List[Message]] = defaultdict(list)
        self._types: Dict[str, str] = {}          # agent_id -> "ambulance" | "hospital" | ...
        self.log: List[Message] = []              # delivered history (UI log + metrics)
        self.dropped: List[Message] = []          # lost messages (robustness testing)
        self._pending: List[Tuple[int, Message]] = []  # (deliver_at_step, msg)
        # model injects: distance_fn(agent_id_a, agent_id_b) -> travel time (for radius broadcast)
        self.distance_fn: Optional[Callable[[str, str], float]] = None
        # robustness: probability of losing a message (0 = off)
        self.drop_prob = 0.0
        self._rng = random.Random(seed)
        # delayed delivery: hold messages this many steps (0 = off)
        self.delay_steps = 0
        # dev safety net: raise if a message's content doesn't match communication/schemas.py
        self.strict = True

    # --- registry
    def register(self, agent_id: str, agent_type: str):
        self._types[agent_id] = agent_type
        self._mailboxes.setdefault(agent_id, [])

    def unregister(self, agent_id: str):
        self._types.pop(agent_id, None)
        self._mailboxes.pop(agent_id, None)
        self._pending = [(t, m) for t, m in self._pending if m.receiver != agent_id]

    # --- sending
    def send(self, msg: Message) -> Message:
        if self.strict:
            errs = validate_content(msg.performative, msg.content)
            if errs:
                raise ValueError(f"Bad {msg.performative.value} from {msg.sender}: {errs}")
        self._counter += 1
        msg.id, msg.time = f"msg_{self._counter:04d}", self.time
        # robustness: message loss (seeded -> reproducible per-seed runs)
        if self.drop_prob > 0.0 and self._rng.random() < self.drop_prob:
            self.dropped.append(msg)              # recorded but NOT delivered
            return msg
        self.log.append(msg)
        if self.delay_steps > 0:
            self._pending.append((msg.time + self.delay_steps, msg))
        else:
            self._deliver(msg)
        return msg

    def _deliver(self, msg: Message):
        if msg.receiver in self._mailboxes:
            self._mailboxes[msg.receiver].append(msg)

    def tick(self, time: int):
        """Deliver delayed messages whose time has come. Called once per model.step()."""
        self.time = time
        ready = [(t, m) for t, m in self._pending if t <= time]
        self._pending = [(t, m) for t, m in self._pending if t > time]
        for _, m in ready:
            self._deliver(m)

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    def broadcast(self, sender: str, performative: Performative, conversation_id: str,
                  content: dict, receiver_type: str, radius: Optional[float] = None):
        """Local broadcast: send to every agent of receiver_type within `radius` (travel time)."""
        for aid, atype in list(self._types.items()):
            if atype != receiver_type or aid == sender:
                continue
            if radius is not None and self.distance_fn and self.distance_fn(sender, aid) > radius:
                continue
            self.send(Message(performative, sender, aid, conversation_id, dict(content)))

    # --- receiving
    def read_inbox(self, agent_id: str) -> List[Message]:
        """Drain & return the agent's inbox."""
        msgs, self._mailboxes[agent_id] = self._mailboxes[agent_id], []
        return msgs

    def messages_per_conversation(self) -> Dict[str, int]:
        out: Dict[str, int] = defaultdict(int)
        for m in self.log:
            out[m.conversation_id] += 1
        return dict(out)
