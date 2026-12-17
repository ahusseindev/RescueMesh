
"""Ambulance Agent. OWNER: Ambulance Agent
States: Idle -> Bidding -> EnRoute -> OnScene -> Transporting -> AtHospital -> Returning -> Idle
"""

import networkx as nx

from .base_agent import BaseAgent
from communication.message import Performative as P
from communication import negotiation as neg
from planning import routing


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
            eta=None,
            utility=None,
            task_conversation=None,
            task_location=None
        )

        # conversation_id -> details of our sent proposal
        self._bids = {}

        self._last_beacon = -1

        self.goal = "reach incident fast, stabilise, deliver to suitable hospital"

    def reason(self, percepts):
        return percepts.get("inbox", [])

    def _refuse(self, msg, reason):
        return {
            "type": "REFUSE",
            "receiver": msg.sender,
            "conversation_id": msg.conversation_id,
            "content": {"reason": reason}
        }

    def _handle_cfp(self, msg, available=True):
        content = msg.content
        status = self.state["status"]

        # Idle and Returning can normally bid.
        # EnRoute may bid only when the new incident is worth preempting for.
        if not available or status not in ("Idle", "Returning", "EnRoute"):
            return self._refuse(msg, "busy")

        if content["required_equipment"] == "ALS" and self.equipment == "BLS":
            return self._refuse(msg, "equipment")

        incident_location = content["location"]

        try:
            eta = self.model.city.travel_time(
                self.location,
                incident_location
            )
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return self._refuse(msg, "far")

        if eta > 0.8 * self.model.city.max_travel_time():
            return self._refuse(msg, "far")

        eta_norm = self.model.city.eta_norm(eta)

        # Count other idle ambulances as available neighbours.
        idle_neighbours = sum(
            1 for ambulance in self.model.ambulances
            if ambulance.id != self.id
            and ambulance.state.get("status") == "Idle"
        )

        opportunity_cost = 1.0 / (1 + idle_neighbours)

        utility = neg.ambulance_utility(
            eta_norm=eta_norm,
            severity=content["severity"],
            equipment_match=1.0,
            opportunity_cost=opportunity_cost
        )

        # An ambulance already travelling may bid only if the new
        # incident is sufficiently better than its current mission.
        if status == "EnRoute":
            current_utility = self.state.get("utility")

            if current_utility is None or not neg.should_preempt(
                utility,
                current_utility,
                on_scene_yet=False
            ):
                return self._refuse(msg, "higher_priority")

        return {
            "type": "PROPOSE",
            "receiver": msg.sender,
            "conversation_id": msg.conversation_id,
            "content": {
                "eta": float(eta),
                "utility": float(utility),
                "equipment": self.equipment
            },
            "utility_value": float(utility),
            "incident_location": incident_location
        }

    def _prepare_acceptances(self, messages):
        """Resolve all ACCEPT_PROPOSAL messages received this step."""

        candidates = []

        for msg in messages:
            bid = self._bids.get(msg.conversation_id)

            # Ignore acceptances for proposals we did not send.
            if bid is None or bid["receiver"] != msg.sender:
                continue

            candidates.append({
                "message": msg,
                "utility": bid["utility"],
                "eta": bid["eta"]
            })

        if not candidates:
            return None

        # Highest-utility accepted proposal wins.
        winner = max(candidates, key=lambda item: item["utility"])

        status = self.state["status"]

        if status == "EnRoute":
            current_utility = self.state.get("utility")

            if current_utility is None or not neg.should_preempt(
                winner["utility"],
                current_utility,
                on_scene_yet=False
            ):
                return {
                    "winner": None,
                    "losers": candidates
                }

        elif status not in ("Bidding", "Idle", "Returning"):
            return {
                "winner": None,
                "losers": candidates
            }

        losers = [
            candidate for candidate in candidates
            if candidate is not winner
        ]

        return {
            "winner": winner,
            "losers": losers
        }

    def decide(self, beliefs):
        decisions = []

        accept_messages = [
            msg for msg in beliefs
            if msg.performative == P.ACCEPT_PROPOSAL
        ]

        acceptance = self._prepare_acceptances(accept_messages)

        if acceptance is not None:
            decisions.append({
                "type": "ACCEPT_BATCH",
                "acceptance": acceptance
            })

        available = self.state["status"] in (
            "Idle", "Returning", "EnRoute"
        )

        for msg in beliefs:
            if msg.performative != P.CALL_FOR_PROPOSALS:
                continue

            decision = self._handle_cfp(msg, available=available)
            decisions.append(decision)

            if decision["type"] == "PROPOSE":
                available = False

        return decisions

    def _cancel(self, receiver, conversation_id, reason):
        self.send(
            P.CANCEL,
            receiver,
            conversation_id,
            {"reason": reason}
        )

    def _start_mission(self, msg, utility, eta):
        """Plan the route and commit to the accepted incident."""

        location = msg.content["location"]

        try:
            path, route_eta = routing.plan_route(
                self.model.city,
                self.location,
                location
            )
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            self._cancel(msg.sender, msg.conversation_id, "failure")
            return False

        # Commit the new mission.
        self.state["status"] = "EnRoute"
        self.state["task"] = msg.sender
        self.state["task_conversation"] = msg.conversation_id
        self.state["task_location"] = location
        self.state["route"] = path
        self.state["eta"] = float(route_eta)
        self.state["utility"] = float(utility)

        self.send(
            P.CONFIRM,
            msg.sender,
            msg.conversation_id,
            {"eta": float(route_eta)}
        )

        self.last_decision = (
            f"Accepted mission {msg.sender}; "
            f"ETA {route_eta:.2f}"
        )

        # The accepted proposal is no longer pending.
        self._bids.pop(msg.conversation_id, None)

        return True

    def _handle_acceptance(self, acceptance):
        winner = acceptance["winner"]
        losers = acceptance["losers"]

        # Cancel all accepted offers if no new mission can be committed.
        if winner is None:
            for candidate in losers:
                msg = candidate["message"]
                self._cancel(
                    msg.sender,
                    msg.conversation_id,
                    "conflict"
                )
                self._bids.pop(msg.conversation_id, None)
            return

        winner_msg = winner["message"]

        # If already travelling, cancel the old mission before preemption.
        if self.state["status"] == "EnRoute":
            old_receiver = self.state.get("task")
            old_conversation = self.state.get("task_conversation")

            if old_receiver and old_conversation:
                self._cancel(
                    old_receiver,
                    old_conversation,
                    "preempted"
                )

        # Cancel the other accepted proposals.
        for candidate in losers:
            msg = candidate["message"]
            self._cancel(
                msg.sender,
                msg.conversation_id,
                "conflict"
            )
            self._bids.pop(msg.conversation_id, None)

        self._start_mission(
            winner_msg,
            winner["utility"],
            winner["eta"]
        )

    def _send_status_beacon(self):
        """Broadcast ambulance status every five simulation steps."""

        if self.now == 0 or self.now % 5 != 0 or self._last_beacon == self.now:
            return

        self.broadcast(
            P.STATUS_BEACON,
            f"beacon_{self.id}_{self.now}",
            {
                "location": int(self.location),
                "status": self.state["status"]
            },
            receiver_type="ambulance"
        )

        self._last_beacon = self.now

    def act(self, decisions):
        for decision in decisions or []:

            if decision["type"] == "ACCEPT_BATCH":
                self._handle_acceptance(decision["acceptance"])

            elif decision["type"] == "PROPOSE":
                self.send(
                    P.PROPOSE,
                    decision["receiver"],
                    decision["conversation_id"],
                    decision["content"]
                )

                self._bids[decision["conversation_id"]] = {
                    "receiver": decision["receiver"],
                    "utility": decision["utility_value"],
                    "eta": decision["content"]["eta"]
                }

                if self.state["status"] in ("Idle", "Returning"):
                    self.state["status"] = "Bidding"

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

        self._send_status_beacon()




