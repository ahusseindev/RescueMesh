from agents.incident_agent import (
    classify_severity,
    units_needed,
    required_equipment,
    ROUND_LENGTH,
    SILENCE_STEPS,
)
from communication.message import Message, Performative as P
from communication.schemas import validate_content
from simulation.model import RescueModel
from simulation.scenarios import SCENARIOS
from tests.stubs import make_model, fake_propose


# ------------------------------------------------------------------ helpers
def go(m, inc, t):
    """Move the simulation clock to step t and let the incident act once."""
    m.time = m.bus.time = t
    inc.step()


def say(m, performative, frm, inc, **content):
    """Pretend to be an ambulance talking to the incident."""
    m.bus.send(Message(performative, frm, inc.id, inc.id, content))


def cfps(m):
    return [x for x in m.bus.log if x.performative == P.CALL_FOR_PROPOSALS]


def sent(m, performative):
    return [
        (x.performative, x.receiver)
        for x in m.bus.log
        if x.performative == performative
    ]


def new_incident(victims=1, severity=2):
    m = make_model()
    inc = m.submit_report(
        dict(location=3, type="traffic", severity=severity, victims=victims)
    )
    inc.step()  # step 0: sends the first CFP
    return m, inc


def assigned_incident(victims=1):
    """Incident with ambulance_1 offering, accepted and confirmed (1-unit case)."""
    m, inc = new_incident(victims)
    fake_propose(m, "ambulance_1", inc.id, inc.id, eta=3.0)
    inc.step()
    go(m, inc, ROUND_LENGTH)  # award
    say(m, P.CONFIRM, "ambulance_1", inc, eta=3.0)
    go(m, inc, ROUND_LENGTH)  # confirm -> Assigned
    return m, inc


# ------------------------------------------------------------------ phase 1
def test_classify_severity():
    assert classify_severity({"severity": 3, "victims": 1}) == 3
    assert classify_severity({"severity": 3, "victims": 3}) == 4  # 3+ victims -> +1
    assert classify_severity({"severity": 4, "victims": 5}) == 4  # never above 4
    assert classify_severity({}) == 1  # missing -> 1

def test_incident_stores_classified_severity_in_report():
    m = make_model()
    report = dict(location=3, type="traffic", severity=2, victims=3)

    inc = m.submit_report(report)

    assert report["severity"] == 3
    assert inc.state["severity"] == 3

def test_units_needed():
    assert units_needed({"victims": 1}) == 1
    assert units_needed({"victims": 3}) == 2
    assert units_needed({"victims": 5}) == 3
    assert units_needed({"victims": 9}) == 3  # capped at 3


def test_required_equipment():
    assert required_equipment({"severity": 2, "victims": 1}) == "BLS"
    assert required_equipment({"severity": 3, "victims": 1}) == "ALS"
    assert (
        required_equipment({"severity": 2, "victims": 3}) == "ALS"
    )  # 3 victims -> severity 3


def test_cfp_matches_schema():
    m = make_model()
    inc = m.submit_report(dict(location=3, type="traffic", severity=2, victims=5))
    cfp = inc._build_cfp()
    assert validate_content(P.CALL_FOR_PROPOSALS, cfp) == []
    assert (
        cfp["units_needed"] == 3
        and cfp["required_equipment"] == "ALS"
        and cfp["round"] == 1
    )


# ------------------------------------------------------------------ phase 2
def test_first_step_broadcasts_cfp():
    m, inc = new_incident(victims=5)
    assert (
        inc.state["status"] == "Negotiating" and inc.state["deadline"] == ROUND_LENGTH
    )
    assert len(cfps(m)) == 2
    assert {x.receiver for x in cfps(m)} == {"ambulance_1", "ambulance_2"}  # one per ambulance inside the radius
    assert all(validate_content(P.CALL_FOR_PROPOSALS, x.content) == [] for x in cfps(m))


def test_award_best_offer():
    m, inc = new_incident()
    for amb, eta in (("ambulance_0", 6.0), ("ambulance_1", 3.0), ("ambulance_2", 9.0)):
        fake_propose(m, amb, inc.id, inc.id, eta=eta)
    inc.step()
    go(m, inc, ROUND_LENGTH)
    assert sent(m, P.ACCEPT_PROPOSAL) == [
        (P.ACCEPT_PROPOSAL, "ambulance_1")
    ]  # fastest wins
    assert len(sent(m, P.REJECT_PROPOSAL)) == 2
    table = inc.state["award_table"]
    assert [r["sender"] for r in table] == ["ambulance_1", "ambulance_0", "ambulance_2"]
    assert [r["winner"] for r in table] == [True, False, False]
    assert "ambulance_1" in inc.last_decision


def test_award_prefers_matching_equipment():
    m, inc = new_incident(severity=2)  # needs BLS
    fake_propose(m, "ambulance_0", inc.id, inc.id, eta=3.0, equipment="ALS")
    fake_propose(m, "ambulance_1", inc.id, inc.id, eta=3.0, equipment="BLS")
    inc.step()
    go(m, inc, ROUND_LENGTH)
    assert sent(m, P.ACCEPT_PROPOSAL) == [
        (P.ACCEPT_PROPOSAL, "ambulance_1")
    ]  # exact match wins


def test_confirm_makes_incident_assigned():
    m, inc = assigned_incident()
    assert inc.state["status"] == "Assigned"
    assert inc.state["assigned"] == ["ambulance_1"]


def test_no_offers_widens_radius_and_reannounces():
    m, inc = new_incident()
    radius, urgency = inc.state["radius"], inc.state["urgency"]
    go(m, inc, ROUND_LENGTH)  # deadline passed, nobody answered
    assert inc.state["round"] == 2
    assert inc.state["radius"] == radius * 1.5
    assert inc.state["urgency"] > urgency
    assert max(x.content["round"] for x in cfps(m)) == 2
    assert "no offers" in inc.last_decision


def test_fewer_offers_than_units_asks_again_for_the_rest():
    m, inc = new_incident(victims=5)  # needs 3 units
    fake_propose(m, "ambulance_0", inc.id, inc.id, eta=3.0)
    fake_propose(m, "ambulance_1", inc.id, inc.id, eta=4.0)
    inc.step()
    go(m, inc, ROUND_LENGTH)
    assert len(sent(m, P.ACCEPT_PROPOSAL)) == 2
    say(m, P.CONFIRM, "ambulance_0", inc, eta=3.0)
    say(m, P.CONFIRM, "ambulance_1", inc, eta=4.0)
    go(m, inc, ROUND_LENGTH + 1)
    assert inc.state["round"] == 2 and inc.state["status"] == "Negotiating"
    assert cfps(m)[-1].content["units_needed"] == 1  # only the missing one


def test_silent_winner_is_replaced():
    m, inc = new_incident()
    fake_propose(m, "ambulance_0", inc.id, inc.id, eta=3.0)
    inc.step()
    go(m, inc, ROUND_LENGTH)  # ACCEPT sent, no CONFIRM comes back
    go(m, inc, ROUND_LENGTH + 2)  # CONFIRM_TIMEOUT passed
    assert inc.state["round"] == 2 and inc.state["assigned"] == []


def test_late_offer_is_rejected():
    m, inc = new_incident()
    fake_propose(m, "ambulance_0", inc.id, inc.id, eta=3.0)
    inc.step()
    go(m, inc, ROUND_LENGTH)  # round closed, ambulance_0 accepted
    fake_propose(m, "ambulance_2", inc.id, inc.id, eta=2.0)  # too late
    go(m, inc, ROUND_LENGTH)
    assert (P.REJECT_PROPOSAL, "ambulance_2") in sent(m, P.REJECT_PROPOSAL)
    assert [r["sender"] for r in inc.state["award_table"]] == ["ambulance_0"]


# ------------------------------------------------------------------ phase 3
def test_full_life_cycle_resolves_and_shuts_down():
    m, inc = assigned_incident(victims=1)
    say(m, P.STATUS_UPDATE, "ambulance_1", inc, status="OnScene")
    go(m, inc, 8)
    assert inc.state["status"] == "OnScene"
    say(m, P.STATUS_UPDATE, "ambulance_1", inc, status="Delivered")
    go(m, inc, 12)
    assert inc.state["status"] == "Resolved"
    assert inc.id not in m.bus._types  # unregistered from the bus


def test_two_units_resolve_only_after_all_victims_delivered():
    m, inc = new_incident(victims=3)  # 2 units (3 victims -> severity 3 -> ALS)
    fake_propose(m, "ambulance_0", inc.id, inc.id, eta=3.0, equipment="ALS")
    fake_propose(m, "ambulance_2", inc.id, inc.id, eta=4.0, equipment="ALS")
    inc.step()
    go(m, inc, ROUND_LENGTH)
    for amb in ("ambulance_0", "ambulance_2"):
        say(m, P.CONFIRM, amb, inc, eta=4.0)
    go(m, inc, ROUND_LENGTH)
    assert inc.state["status"] == "Assigned"
    say(m, P.STATUS_UPDATE, "ambulance_0", inc, status="Delivered")
    go(m, inc, 8)
    assert inc.state["status"] != "Resolved"  # one victim still waits
    say(m, P.STATUS_UPDATE, "ambulance_2", inc, status="Delivered")
    go(m, inc, 9)
    assert inc.state["status"] == "Resolved"


def test_silent_assigned_ambulance_triggers_new_cfp():
    m, inc = assigned_incident()  # confirmed with eta 3 at step ROUND_LENGTH
    rounds = len(cfps(m))
    go(m, inc, ROUND_LENGTH + 3 + SILENCE_STEPS - 1)  # still inside the silence allowance
    assert len(cfps(m)) == rounds and inc.state["status"] == "Assigned"
    go(m, inc, ROUND_LENGTH + 3 + SILENCE_STEPS)  # eta + 8 silent steps passed
    assert inc.state["assigned"] == [] and inc.state["round"] == 2
    assert len(cfps(m)) > rounds


# ------------------------------------------------------------------ phase 4
def test_cancel_preempted_opens_a_new_round():
    m, inc = assigned_incident()
    say(m, P.CANCEL, "ambulance_1", inc, reason="preempted")
    go(m, inc, 5)
    assert inc.state["assigned"] == [] and inc.state["round"] == 2
    assert inc.state["status"] == "Negotiating"
    assert cfps(m)[-1].content["units_needed"] == 1
    assert "preempted" in inc.last_decision
def test_cancel_failure_opens_a_new_round():
    m, inc = assigned_incident()

    say(m, P.CANCEL, "ambulance_1", inc, reason="failure")
    go(m, inc, 5)

    assert inc.state["assigned"] == []
    assert inc.state["round"] == 2
    assert inc.state["status"] == "Negotiating"
    assert cfps(m)[-1].content["units_needed"] == 1
    assert "failure" in inc.last_decision


def test_failure_status_opens_a_new_round():
    m, inc = assigned_incident()
    say(m, P.STATUS_UPDATE, "ambulance_1", inc, status="Failed")
    go(m, inc, 5)
    assert inc.state["round"] == 2 and inc.state["assigned"] == []


def test_at_most_one_cfp_round_every_three_steps():
    m = make_model()
    inc = m.submit_report(dict(location=3, type="traffic", severity=4, victims=1))
    urgencies = []
    for _ in range(12):
        m.step()
        urgencies.append(inc.state["urgency"])
    rounds = max(x.content["round"] for x in cfps(m))
    assert rounds <= 12 // ROUND_LENGTH + 1
    assert urgencies[-1] > urgencies[0]  # urgency keeps rising while nobody answers

def test_urgency_increases_with_waiting_time():
    m = make_model()
    inc = m.submit_report(
        dict(location=3, type="traffic", severity=2, victims=1)
    )

    initial = inc.state["urgency"]

    go(m, inc, 3)
    after_three_steps = inc.state["urgency"]

    assert abs(after_three_steps - (initial + 0.15)) < 1e-9
    assert after_three_steps > initial


def test_ui_fields_are_readable():
    m, inc = new_incident()
    fake_propose(m, "ambulance_0", inc.id, inc.id, eta=3.0)
    inc.step()
    go(m, inc, ROUND_LENGTH)
    info = inc.explain()
    assert info["last_decision"] and info["state"]["award_table"][0]["winner"] is True
    row = info["state"]["award_table"][0]
    assert {"sender", "eta", "utility", "equipment", "score", "winner"} <= set(row)


def test_whole_simulation_runs_with_incidents():
    for name in ("S1_low_load", "S2_high_load", "S5_critical_shortage"):
        RescueModel(SCENARIOS[name]).run(60)  # no exception
