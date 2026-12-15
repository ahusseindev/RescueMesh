"""Ambulance Agent.  OWNER: Ambulance Agent
States: Idle -> Bidding -> EnRoute -> OnScene -> Transporting -> AtHospital -> Returning -> Idle"""
from .base_agent import BaseAgent
from .ambulance_motion import MotionMixin
from communication.message import Performative as P
from communication import negotiation as neg
from planning import routing


class AmbulanceAgent(MotionMixin, BaseAgent):
    agent_type = "ambulance"

    def __init__(self, agent_id, model, location, equipment="BLS"):
        super().__init__(agent_id, model)
        self.location = location
        self.equipment = equipment                 # "BLS" | "ALS"
        self.state.update(status="Idle", task=None, patient=None, route=[], eta=None)
        self.goal = "reach incident fast, stabilise, deliver to suitable hospital"

    def reason(self, percepts):
        # TODO: handle CFP (compute ETA via routing, utility), UPDATE_ROAD (replan), hospital replies
        return percepts

    def decide(self, beliefs):
        # TODO: PROPOSE or REFUSE | preemption check | choose hospital with neg.hospital_score
        return None

    def act(self, decision):
        # TODO: send messages, move one step along route, treat on scene, handover
        self.advance()
