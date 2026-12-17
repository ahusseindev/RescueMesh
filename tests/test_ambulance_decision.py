
from tests.stubs import make_model, fake_cfp
from communication.message import Performative as P

def test_busy_ambulance_refuses_cfp():
    model = make_model()
    ambulance = model.ambulances[0]

    ambulance.state["status"] = "EnRoute"

    fake_cfp(model, ambulance.id)
    ambulance.step()

    msg = model.bus.log[-1]

    assert msg.performative == P.REFUSE
    assert msg.content["reason"] == "busy"

def test_bls_ambulance_refuses_als_request():
    model = make_model()

    ambulance = next(
        a for a in model.ambulances if a.equipment == "BLS"
    )

    fake_cfp(
        model,
        ambulance.id,
        equipment="ALS"
    )

    ambulance.step()

    msg = model.bus.log[-1]

    assert msg.performative == P.REFUSE
    assert msg.content["reason"] == "equipment"

def test_ambulance_refuses_far_incident(monkeypatch):
    model = make_model()
    ambulance = model.ambulances[0]

    max_eta = model.city.max_travel_time()

    monkeypatch.setattr(
        model.city,
        "travel_time",
        lambda src, dst: max_eta * 0.9
    )

    fake_cfp(
        model,
        ambulance.id,
        location=1
    )

    ambulance.step()

    msg = model.bus.log[-1]

    assert msg.performative == P.REFUSE
    assert msg.content["reason"] == "far"

def test_idle_ambulance_proposes_cfp():
    model = make_model()
    ambulance = model.ambulances[0]

    fake_cfp(
        model,
        ambulance.id,
        location=ambulance.location,
        equipment="BLS"
    )

    ambulance.step()

    msg = model.bus.log[-1]

    assert msg.performative == P.PROPOSE
    assert "eta" in msg.content
    assert "utility" in msg.content
    assert msg.content["equipment"] == ambulance.equipment

    assert ambulance.state["status"] == "Bidding"