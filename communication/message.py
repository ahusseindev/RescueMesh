"""FIPA-ACL style message schema.  OWNER: Communication & Negotiation
!! INTERFACE FREEZE: don't change field names without telling the whole team !!
"""
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Dict


class Performative(str, Enum):
    # Contract Net (Incident <-> Ambulance)
    CALL_FOR_PROPOSALS = "CALL_FOR_PROPOSALS"
    PROPOSE = "PROPOSE"
    REFUSE = "REFUSE"
    ACCEPT_PROPOSAL = "ACCEPT_PROPOSAL"
    REJECT_PROPOSAL = "REJECT_PROPOSAL"
    CONFIRM = "CONFIRM"
    CANCEL = "CANCEL"
    STATUS_UPDATE = "STATUS_UPDATE"
    STATUS_BEACON = "STATUS_BEACON"
    # Traffic
    UPDATE_ROAD = "UPDATE_ROAD"
    # Ambulance <-> Hospital
    HOSPITAL_QUERY = "HOSPITAL_QUERY"
    HOSPITAL_INFORM = "HOSPITAL_INFORM"
    BED_REQUEST = "BED_REQUEST"
    ACCEPT_BED = "ACCEPT_BED"
    REJECT_BED = "REJECT_BED"
    COUNTER_OFFER = "COUNTER_OFFER"
    HANDOVER = "HANDOVER"


@dataclass
class Message:
    performative: Performative
    sender: str
    receiver: str                      # agent id, or "*" for broadcast (bus expands it)
    conversation_id: str               # e.g. incident id -> ties a negotiation together
    content: Dict[str, Any] = field(default_factory=dict)
    id: str = ""                       # filled by the bus
    time: int = 0                      # filled by the bus

    def to_dict(self) -> dict:
        d = asdict(self)
        d["performative"] = self.performative.value
        return d
