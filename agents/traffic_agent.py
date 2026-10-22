"""Traffic Agent: changes road weights, never commands anyone.  OWNER: Environment & Traffic
weight = base * (1 + congestion(t))"""
from .base_agent import BaseAgent
from communication.message import Performative as P


class TrafficAgent(BaseAgent):
    agent_type = "traffic"

    def __init__(self, agent_id, model):
        super().__init__(agent_id, model)
        self.goal = "keep road conditions realistically dynamic"

    def reason(self, percepts):
        # TODO: stochastic congestion model, scenario events (closures from config/UI)
        return percepts

    def decide(self, beliefs):
        return None

    def act(self, decision):
        # TODO: update city weights/closures + broadcast UPDATE_ROAD to affected ambulances
        pass
