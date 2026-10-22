"""Incident Agent = Contract Net INITIATOR.  OWNER: Incident Agent
States: New / Negotiating / Assigned / OnScene / Resolved"""
from .base_agent import BaseAgent
from communication.message import Performative as P
from communication import negotiation as neg


class IncidentAgent(BaseAgent):
    agent_type = "incident"

    def __init__(self, agent_id, model, report):
        super().__init__(agent_id, model)
        self.report = report                       # {location,type,severity,victims}
        self.state.update(status="New", created=model.time, proposals=[], assigned=[], needed=1)
        self.goal = "get enough suitable ambulances ASAP"

    def reason(self, percepts):
        # TODO: classify severity (rule-based), estimate units needed, sort proposals by award_score
        return percepts

    def decide(self, beliefs):
        # TODO: if New -> broadcast CFP | if deadline passed -> award top-k | if no bids -> widen radius & rerun
        return None

    def act(self, decision):
        # TODO: send CFP / ACCEPT_PROPOSAL / REJECT_PROPOSAL / close incident
        pass
