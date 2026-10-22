"""Message Bus: transports messages ONLY. No decision logic here.  OWNER: Communication & Negotiation"""
from collections import defaultdict
from typing import Callable, Dict, List, Optional
from .message import Message, Performative
from .schemas import validate_content


class MessageBus:
    def __init__(self):
        self.time = 0
        self._counter = 0
        self._mailboxes: Dict[str, List[Message]] = defaultdict(list)
        self._types: Dict[str, str] = {}          # agent_id -> "ambulance" | "hospital" | ...
        self.log: List[Message] = []              # full history (UI log + metrics)
        # model injects: distance_fn(agent_id_a, agent_id_b) -> travel time (for radius broadcast)
        self.distance_fn: Optional[Callable[[str, str], float]] = None
        # optional robustness test: probability of losing a message (0 = off)
        self.drop_prob = 0.0
        # dev safety net: raise if a message's content doesn't match communication/schemas.py
        self.strict = True

    # --- registry
    def register(self, agent_id: str, agent_type: str):
        self._types[agent_id] = agent_type
        self._mailboxes.setdefault(agent_id, [])

    def unregister(self, agent_id: str):
        self._types.pop(agent_id, None)
        self._mailboxes.pop(agent_id, None)

    # --- sending
    def send(self, msg: Message) -> Message:
        if self.strict:
            errs = validate_content(msg.performative, msg.content)
            if errs:
                raise ValueError(f"Bad {msg.performative.value} from {msg.sender}: {errs}")
        self._counter += 1
        msg.id, msg.time = f"msg_{self._counter:04d}", self.time
        self.log.append(msg)
        if msg.receiver in self._mailboxes:
            self._mailboxes[msg.receiver].append(msg)
        return msg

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
