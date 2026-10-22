"""Base class for ALL agents: Perceive -> Reason -> Decide -> Act.  OWNER: Core & Architecture
Do not put agent-specific logic here."""
from abc import ABC, abstractmethod
from communication.message import Message


class BaseAgent(ABC):
    agent_type = "base"

    def __init__(self, agent_id, model):
        self.id = agent_id
        self.model = model                 # access: model.bus, model.city, model.time, model.metrics
        self.state = {}                    # free-form dict shown in the UI
        self.goal = None
        self.last_decision = None          # human-readable string for the Decision Explanation panel
        model.bus.register(agent_id, self.agent_type)

    # ---- the autonomy loop (Section 8)
    def step(self):
        percepts = self.perceive()
        beliefs = self.reason(percepts)
        decision = self.decide(beliefs)
        self.act(decision)

    def perceive(self):
        """Default: read the inbox. Subclasses may add local sensing."""
        return {"inbox": self.model.bus.read_inbox(self.id)}

    @abstractmethod
    def reason(self, percepts): ...
    @abstractmethod
    def decide(self, beliefs): ...
    @abstractmethod
    def act(self, decision): ...

    # ---- helpers
    @property
    def now(self):
        return self.model.time

    def send(self, performative, receiver, conversation_id, content=None):
        return self.model.bus.send(Message(performative, self.id, receiver, conversation_id, content or {}))

    def broadcast(self, performative, conversation_id, content, receiver_type, radius=None):
        self.model.bus.broadcast(self.id, performative, conversation_id, content, receiver_type, radius)

    def shutdown(self):
        self.model.bus.unregister(self.id)

    def explain(self):
        """Used by the UI 'Decision Explanation' panel. Subclasses may extend."""
        return {"id": self.id, "type": self.agent_type, "state": dict(self.state),
                "goal": self.goal, "last_decision": self.last_decision}
