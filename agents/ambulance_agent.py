
"""Ambulance Agent. OWNER: Ambulance Agent
States: Idle -> Bidding -> EnRoute -> OnScene -> Transporting -> AtHospital -> Returning -> Idle
"""

import networkx as nx

from .base_agent import BaseAgent
from communication.message import Performative as P
from communication import negotiation as neg

class AmbulanceAgent(BaseAgent):
    agent_type = "ambulance"

    def __init__(self, agent_id, model, location, equipment="BLS"):
        super().__init__(agent_id, model)

        self.location = location
        self.equipment = equipment

        self.state.update(
            status="Idle",
            task=None,
            patient=None,
            route=[],
            eta=None
        )

        self.goal = "reach incident fast, stabilise, deliver to suitable hospital"

    def reason(self, percepts):
        """Read incoming messages and pass them to the decision stage."""
        return percepts.get("inbox", [])

    def _handle_cfp(self, msg, available=True):
        """Evaluate one Call For Proposals message."""

        content = msg.content

        
        if not available or self.state["status"] not in ("Idle", "Returning"):
            return {
                "type": "REFUSE",
                "receiver": msg.sender,
                "conversation_id": msg.conversation_id,
                "content": {"reason": "busy"}
            }

        
        required = content["required_equipment"]

        if required == "ALS" and self.equipment == "BLS":
            return {
                "type": "REFUSE",
                "receiver": msg.sender,
                "conversation_id": msg.conversation_id,
                "content": {"reason": "equipment"}
            }

     
        incident_location = content["location"]

        try:
            eta = self.model.city.travel_time(
                self.location,
                incident_location
            )
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return {
                "type": "REFUSE",
                "receiver": msg.sender,
                "conversation_id": msg.conversation_id,
                "content": {"reason": "far"}
            }

        max_eta = 0.8 * self.model.city.max_travel_time()

        if eta > max_eta:
            return {
                "type": "REFUSE",
                "receiver": msg.sender,
                "conversation_id": msg.conversation_id,
                "content": {"reason": "far"}
            }

        
        eta_norm = self.model.city.eta_norm(eta)

        equipment_match = 1.0

        # Phase 1: opportunity cost is initially zero.
        # It will be calculated using nearby idle ambulances in Phase 2.
        opportunity_cost = 0.0

        utility = neg.ambulance_utility(
            eta_norm=eta_norm,
            severity=content["severity"],
            equipment_match=equipment_match,
            opportunity_cost=opportunity_cost
        )

        return {
            "type": "PROPOSE",
            "receiver": msg.sender,
            "conversation_id": msg.conversation_id,
            "content": {
                "eta": float(eta),
                "utility": float(utility),
                "equipment": self.equipment
            }
        }

    def decide(self, beliefs):
        """Evaluate CFP messages and prepare responses."""

        decisions = []
        available = self.state["status"] in ("Idle", "Returning")

        for msg in beliefs:
            if msg.performative != P.CALL_FOR_PROPOSALS:
                continue

            decision = self._handle_cfp(msg, available=available)
            decisions.append(decision)

            # One ambulance should not bid for multiple incidents
            # in the same decision cycle.
            if decision["type"] == "PROPOSE":
                available = False

        return decisions

    def act(self, decisions):
        """Send the prepared responses."""

        for decision in decisions or []:
            if decision["type"] == "PROPOSE":
                self.send(
                    P.PROPOSE,
                    decision["receiver"],
                    decision["conversation_id"],
                    decision["content"]
                )

                self.state["status"] = "Bidding"
                self.state["eta"] = decision["content"]["eta"]

                self.last_decision = (
                    f"Proposed to {decision['receiver']} "
                    f"with ETA {decision['content']['eta']:.2f}"
                )

            elif decision["type"] == "REFUSE":
                self.send(
                    P.REFUSE,
                    decision["receiver"],
                    decision["conversation_id"],
                    decision["content"]
                )

                self.last_decision = (
                    f"Refused CFP from {decision['receiver']}: "
                    f"{decision['content']['reason']}"
                )



