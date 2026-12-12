"""Incident Agent = Contract Net INITIATOR.  OWNER: Incident Agent
States: New / Negotiating / Assigned / OnScene / Resolved"""
from .base_agent import BaseAgent
from communication.message import Performative as P
from communication import negotiation as neg
import math
def classify_severity(report):
    """Rule-based severity classification (1..4, 4 = critical).

    Rules:
    1. Start from report["severity"] (1 if it is missing).
    2. If there are 3 or more victims, severity goes up by 1.
    3. The result is always kept between 1 and 4.
    """
    severity = report.get("severity", 1)
    if report.get("victims", 1) >= 3:
        severity += 1
    return max(1, min(4, severity))

def units_needed(report):
    """How many ambulances the incident needs: min(3, ceil(victims / 2))."""
    return min(3, math.ceil(report.get("victims", 1) / 2))


def required_equipment(report):
    """ALS (advanced) for severity >= 3, otherwise BLS (basic)."""
    return "ALS" if classify_severity(report) >= 3 else "BLS"


class IncidentAgent(BaseAgent):
    agent_type = "incident"

    def __init__(self, agent_id, model, report):
        super().__init__(agent_id, model)
        self.report = report                       # {location,type,severity,victims}
        self.state.update(status="New", created=model.time, proposals=[], assigned=[],
                          severity=classify_severity(report), needed=units_needed(report), round=1)
        self.goal = "get enough suitable ambulances ASAP"

    def _build_cfp(self):
        """Build the content of a CALL_FOR_PROPOSALS message (see communication/schemas.py)."""
        return dict(
            incident_id=self.id,
            location=self.report["location"],
            severity=self.state["severity"],
            victims=self.report["victims"],
            units_needed=self.state["needed"],
            required_equipment=required_equipment(self.report),
            deadline=self.now + 3,
            round=self.state["round"],
        )
    def reason(self, percepts):
        # TODO: classify severity (rule-based), estimate units needed, sort proposals by award_score
        return percepts

    def decide(self, beliefs):
        # TODO: if New -> broadcast CFP | if deadline passed -> award top-k | if no bids -> widen radius & rerun
        return None

    def act(self, decision):
        # TODO: send CFP / ACCEPT_PROPOSAL / REJECT_PROPOSAL / close incident
        pass
