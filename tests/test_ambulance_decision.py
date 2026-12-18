
from tests.stubs import make_model, fake_cfp
from communication.message import Performative as P

def test_busy_ambulance_refuses_cfp():
    model = make_model()
    ambulance = model.ambulances[0]

    ambulance.state["status"] = "OnScene"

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


from communication.message import Message


def test_accept_proposal_starts_mission_and_confirms():
    model = make_model()
    ambulance = model.ambulances[0]

    fake_cfp(
        model,
        ambulance.id,
        incident_id="incident_A",
        location=ambulance.location
    )
    ambulance.step()

    accept = Message(
        P.ACCEPT_PROPOSAL,
        "incident_A",
        ambulance.id,
        "incident_A",
        {
            "location": ambulance.location,
            "severity": 3
        }
    )
    model.bus.send(accept)

    ambulance.step()

    confirms = [
        msg for msg in model.bus.log
        if msg.performative == P.CONFIRM
    ]

    assert len(confirms) == 1
    assert ambulance.state["status"] == "EnRoute"
    assert ambulance.state["task"] == "incident_A"
    assert ambulance.state["route"]


def test_higher_utility_wins_conflict():
    model = make_model()
    ambulance = model.ambulances[0]

    ambulance.state["status"] = "Bidding"

    ambulance._bids = {
        "incident_A": {
            "receiver": "incident_A",
            "utility": 0.4,
            "eta": 5.0
        },
        "incident_B": {
            "receiver": "incident_B",
            "utility": 0.9,
            "eta": 2.0
        }
    }

    for incident_id in ("incident_A", "incident_B"):
        model.bus.send(
            Message(
                P.ACCEPT_PROPOSAL,
                incident_id,
                ambulance.id,
                incident_id,
                {
                    "location": ambulance.location,
                    "severity": 3
                }
            )
        )

    ambulance.step()

    assert ambulance.state["task"] == "incident_B"

    cancels = [
        msg for msg in model.bus.log
        if msg.performative == P.CANCEL
    ]

    assert any(
        msg.receiver == "incident_A"
        and msg.content["reason"] == "conflict"
        for msg in cancels
    )


def test_critical_mission_preempts_current_mission():
    model = make_model()
    ambulance = model.ambulances[0]

    ambulance.state.update(
        status="EnRoute",
        task="old_incident",
        task_conversation="old_incident",
        task_location=ambulance.location,
        utility=0.2
    )

    ambulance._bids["critical_incident"] = {
        "receiver": "critical_incident",
        "utility": 0.9,
        "eta": 2.0
    }

    model.bus.send(
        Message(
            P.ACCEPT_PROPOSAL,
            "critical_incident",
            ambulance.id,
            "critical_incident",
            {
                "location": ambulance.location,
                "severity": 4
            }
        )
    )

    ambulance.step()

    assert ambulance.state["task"] == "critical_incident"

    cancels = [
        msg for msg in model.bus.log
        if msg.performative == P.CANCEL
    ]

    assert any(
        msg.receiver == "old_incident"
        and msg.content["reason"] == "preempted"
        for msg in cancels
    )


def test_resolve_double_award_breaks_equal_utility_by_lower_eta():
    model = make_model()
    ambulance = model.ambulances[0]
    ambulance.state["status"] = "Bidding"
    ambulance._bids = {
        "incident_A": {"receiver": "incident_A", "utility": 0.75, "eta": 8.0},
        "incident_B": {"receiver": "incident_B", "utility": 0.75, "eta": 2.0},
    }
    for inc_id in ("incident_A", "incident_B"):
        model.bus.send(
            Message(P.ACCEPT_PROPOSAL, inc_id, ambulance.id, inc_id,
                    {"location": ambulance.location, "severity": 3})
        )
    ambulance.step()
    assert ambulance.state["task"] == "incident_B"


def test_order_by_urgency_picks_higher_severity_cfp_first():
    model = make_model()
    ambulance = model.ambulances[0]
    # Send low-severity CFP first, critical CFP second in the same step
    fake_cfp(model, ambulance.id, incident_id="inc_low", location=ambulance.location, severity=1)
    fake_cfp(model, ambulance.id, incident_id="inc_crit", location=ambulance.location, severity=4)
    ambulance.step()
    proposes = [m for m in model.bus.log if m.performative == P.PROPOSE]
    assert len(proposes) == 1
    assert proposes[0].receiver == "inc_crit"
