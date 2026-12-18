
"""Ambulance Agent. OWNER: Ambulance Agent
States: Idle -> Bidding -> EnRoute -> OnScene -> Transporting -> AtHospital -> Returning -> Idle
"""

import networkx as nx

from .base_agent import BaseAgent
from .ambulance_motion import MotionMixin
from communication.message import Performative as P
from communication import negotiation as neg
from environment.incident_generator import specialty_for
from planning import routing

ENABLE_PREEMPTION = True


class AmbulanceAgent(MotionMixin, BaseAgent):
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
            task_location=None,
            incident_type="traffic",
            severity=2,
        )

        # conversation_id -> details of our sent proposal
        self._bids = {}
        self._neighbour_status = {}
        self._hospital_offers = []
        self._hospital_query_until = None
        self._target_hospital = None
        self._hospital_wait_until = None
        self._bed_request_until = None
        self._bidding_deadline = None

        self._last_beacon = -1

        self.goal = "reach incident fast, stabilise, deliver to suitable hospital"

    def reason(self, percepts):

         self._inbox = percepts.get("inbox", [])
         return self._inbox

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

        # Count other idle neighbours from received STATUS_BEACONs (with fallback if none received yet).
        now = getattr(self.model, "time", 0)
        if self._neighbour_status:
            idle_neighbours = sum(
                1 for st, seen_t in self._neighbour_status.values()
                if st == "Idle" and (now - seen_t) <= 10
            )
        else:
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

            if not ENABLE_PREEMPTION or current_utility is None or not neg.should_preempt(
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
            "incident_location": incident_location,
            "deadline": int(content.get("deadline", getattr(self.model, "time", 0) + 3)),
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
                "id": msg.conversation_id,
                "message": msg,
                "utility": bid["utility"],
                "eta": bid["eta"]
            })

        if not candidates:
            return None

        # Highest-utility accepted proposal wins (with ETA & id tie-breakers).
        winner = neg.resolve_double_award(candidates)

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

        cfps = [
            {
                "msg": msg,
                "urgency": neg.urgency(int(msg.content.get("severity", 2)), 0),
                "severity": int(msg.content.get("severity", 2)),
            }
            for msg in beliefs
            if msg.performative == P.CALL_FOR_PROPOSALS
        ]

        for entry in neg.order_by_urgency(cfps):
            msg = entry["msg"]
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
            self.start_mission(location)
        except (nx.NetworkXException, KeyError):
            self._cancel(msg.sender, msg.conversation_id, "failure")
            return False

        self.state["task"] = msg.sender
        self.state["task_conversation"] = msg.conversation_id
        self.state["task_location"] = location
        self.state["utility"] = float(utility)
        self.state["severity"] = int(msg.content.get("severity", 2))
        self.state["incident_type"] = msg.content.get("incident_type", "traffic")
        self._bidding_deadline = None

        route_eta = self.state["eta"]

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

    def choose_hospital(self):
        self._hospital_offers = []
        delay_pad = 2 * getattr(self.model.bus, "delay_steps", 0)
        self._hospital_query_until = self.now + 2 + delay_pad
        self.broadcast(
            P.HOSPITAL_QUERY,
            self.state.get("task_conversation") or self.id,
            {
                "severity": int(self.state.get("severity", 2)),
                "specialty_needed": specialty_for(self.state.get("incident_type", "traffic")),
            },
            receiver_type="hospital",
        )

    def _request_best_hospital(self):
        if not self._hospital_offers:
            self._hospital_wait_until = self.now + 3
            return
        spec = specialty_for(self.state.get("incident_type", "traffic"))
        sev = int(self.state.get("severity", 2))
        scored = []
        for offer in self._hospital_offers:
            h = self.model.agent(offer["sender"])
            if h is None:
                continue
            tt = self.model.city.travel_time(self.location, h.location)
            spec_match = 1.0 if spec in offer.get("specialties", []) else 0.0
            score = neg.hospital_score(
                self.model.city.eta_norm(tt),
                spec_match,
                offer.get("free_beds", 0),
                offer.get("capacity", 1),
                offer.get("congestion", 0.0),
            )
            scored.append((score, offer["sender"], h.location))
        scored.sort(key=lambda x: x[0], reverse=True)
        self._hospital_offers = [
            {"sender": s, "location": loc, "score": sc} for sc, s, loc in scored
        ]
        if self._hospital_offers:
            top = self._hospital_offers.pop(0)
            self._target_hospital = top["sender"]
            delay_pad = 2 * getattr(self.model.bus, "delay_steps", 0)
            self._bed_request_until = self.now + 4 + delay_pad
            self.send(
                P.BED_REQUEST,
                top["sender"],
                self.state.get("task_conversation") or self.id,
                {
                    "incident_id": self.state.get("task") or self.id,
                    "severity": sev,
                    "specialty_needed": spec,
                    "eta": round(self.model.city.travel_time(self.location, top["location"]), 2),
                },
            )

    def on_arrived_at_hospital(self):
        task = self.state.get("task")
        conv = self.state.get("task_conversation") or task or self.id
        if self._target_hospital:
            self.send(
                P.HANDOVER,
                self._target_hospital,
                conv,
                {"incident_id": task or self.id, "severity": int(self.state.get("severity", 2))},
            )
        if task:
            self.model.metrics.on_hospital_arrival(task, self.now)
            self.send(P.STATUS_UPDATE, task, conv, {"status": "Delivered"})
        self._target_hospital = None
        self.start_return(getattr(self, "home", self.location))

    def _handle_hospital_and_beacon_messages(self, inbox):
        for msg in inbox:
            p = msg.performative
            if p == P.STATUS_BEACON:
                self._neighbour_status[msg.sender] = (msg.content.get("status"), self.now)
            elif p == P.REJECT_PROPOSAL and self.state.get("status") == "Bidding":
                self._bids.pop(msg.conversation_id, None)
                if not self._bids:
                    self.state["status"] = "Idle"
                    self._bidding_deadline = None
            elif p == P.HOSPITAL_INFORM:
                self._hospital_offers.append({"sender": msg.sender, **msg.content})
            elif p == P.ACCEPT_BED:
                self._bed_request_until = None
                h = self.model.agent(msg.sender)
                if h is not None:
                    self._target_hospital = msg.sender
                    self.start_transport(h.location)
            elif p in (P.REJECT_BED, P.COUNTER_OFFER):
                self._bed_request_until = None
                if p == P.COUNTER_OFFER and int(self.state.get("severity", 2)) >= 3:
                    h = self.model.agent(msg.sender)
                    if h is not None:
                        self._target_hospital = msg.sender
                        self.start_transport(h.location)
                        continue
                if self._hospital_offers:
                    nxt = self._hospital_offers.pop(0)
                    self._target_hospital = nxt["sender"]
                    delay_pad = 2 * getattr(self.model.bus, "delay_steps", 0)
                    self._bed_request_until = self.now + 4 + delay_pad
                    self.send(
                        P.BED_REQUEST,
                        nxt["sender"],
                        self.state.get("task_conversation") or self.id,
                        {
                            "incident_id": self.state.get("task") or self.id,
                            "severity": int(self.state.get("severity", 2)),
                            "specialty_needed": specialty_for(self.state.get("incident_type", "traffic")),
                            "eta": round(self.model.city.travel_time(self.location, nxt["location"]), 2),
                        },
                    )
                else:
                    self._hospital_wait_until = self.now + 3

    def act(self, decisions):
        if self.state.get("status") == "Failed":
            return
        inbox = getattr(self, "_inbox", [])
        self.handle_motion_messages(inbox)
        self._handle_hospital_and_beacon_messages(inbox)

        if not any(d["type"] == "ACCEPT_BATCH" for d in (decisions or [])):
            self.advance()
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
                    self._bidding_deadline = decision.get("deadline", self.now + 3) + 2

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

        if self._hospital_query_until is not None and self.now >= self._hospital_query_until:
            self._hospital_query_until = None
            self._request_best_hospital()

        if self._hospital_wait_until is not None and self.now >= self._hospital_wait_until:
            self._hospital_wait_until = None
            self.choose_hospital()

        if self._bed_request_until is not None and self.now >= self._bed_request_until and self.state.get("status") == "OnScene":
            self._bed_request_until = None
            self.choose_hospital()

        if self.state.get("status") == "Bidding" and self._bidding_deadline is not None and self.now >= self._bidding_deadline:
            self.state["status"] = "Idle"
            self._bidding_deadline = None
            self._bids.clear()

        self._send_status_beacon()