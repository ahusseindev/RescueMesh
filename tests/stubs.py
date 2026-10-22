"""Helpers so every owner can test their agent ALONE, without waiting for the others."""
from simulation.model import RescueModel
from simulation.scenarios import BASE
from communication.message import Message, Performative as P


def make_model(**overrides):
    cfg = {**BASE, "incident_rate_per_step": 0.0, **overrides}   # no random incidents by default
    return RescueModel(cfg)


def fake_cfp(model, to, incident_id="incident_X", location=0, severity=3, victims=1,
             units_needed=1, equipment="BLS", deadline=5, round_=1):
    """Pretend to be an Incident agent: put a valid CFP in `to`'s inbox."""
    return model.bus.send(Message(P.CALL_FOR_PROPOSALS, incident_id, to, incident_id, dict(
        incident_id=incident_id, location=location, severity=severity, victims=victims,
        units_needed=units_needed, required_equipment=equipment, deadline=deadline, round=round_)))


def fake_propose(model, frm, to, conv, eta=4.0, utility=0.7, equipment="BLS"):
    """Pretend to be an Ambulance agent answering a CFP."""
    return model.bus.send(Message(P.PROPOSE, frm, to, conv, dict(eta=eta, utility=utility, equipment=equipment)))
