"""Hospital Agent.  OWNER: Hospital Agent"""
from .base_agent import BaseAgent
from communication.message import Performative as P


class HospitalAgent(BaseAgent):
    agent_type = "hospital"

    def __init__(self, agent_id, model, location, capacity=10, specialties=("general",)):
        super().__init__(agent_id, model)
        self.location = location
        self.capacity = capacity
        self.specialties = set(specialties)
        self.state.update(free=capacity, reserved=0, occupied=0, congestion=0.0)
        self.goal = "accept suitable cases without exceeding capacity"

    def reason(self, percepts):
        # TODO: answer HOSPITAL_QUERY, evaluate BED_REQUEST
        return percepts

    def decide(self, beliefs):
        # TODO: ACCEPT_BED / REJECT_BED / COUNTER_OFFER (e.g. critical only); soft-lock w/ timeout
        return None

    def act(self, decision):
        pass
