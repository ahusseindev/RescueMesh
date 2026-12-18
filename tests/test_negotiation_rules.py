"""M1 Phase 2: tie-break rules of resolve_double_award and order of order_by_urgency."""
import itertools

from communication import negotiation as neg


def award(inc_id, utility, eta):
    return {"id": inc_id, "message": None, "utility": utility, "eta": eta}


def test_no_awards_returns_none():
    assert neg.resolve_double_award([]) is None


def test_single_award_wins():
    a = award("incident_1", 0.5, 4.0)
    assert neg.resolve_double_award([a]) is a


def test_higher_utility_wins_even_if_eta_is_higher():
    low = award("incident_1", 0.60, 2.0)
    high = award("incident_2", 0.90, 9.0)
    assert neg.resolve_double_award([low, high]) is high


def test_lower_eta_breaks_utility_tie():
    slow = award("incident_1", 0.80, 7.0)
    fast = award("incident_2", 0.80, 3.0)
    assert neg.resolve_double_award([slow, fast]) is fast


def test_smaller_id_breaks_utility_and_eta_tie():
    big = award("incident_5", 0.80, 3.0)
    small = award("incident_2", 0.80, 3.0)
    assert neg.resolve_double_award([big, small]) is small


def test_id_is_compared_as_number_not_text():
    nine = award("incident_9", 0.80, 3.0)
    ten = award("incident_10", 0.80, 3.0)
    assert neg.resolve_double_award([ten, nine]) is nine


def test_input_order_does_not_change_winner():
    awards = [
        award("incident_3", 0.70, 5.0),
        award("incident_1", 0.90, 8.0),
        award("incident_2", 0.90, 4.0),
    ]
    winners = {id(neg.resolve_double_award(list(p))) for p in itertools.permutations(awards)}
    assert winners == {id(awards[2])}


def test_order_by_urgency_higher_urgency_first():
    incidents = [
        {"id": "incident_1", "urgency": 0.2, "severity": 4},
        {"id": "incident_2", "urgency": 0.9, "severity": 1},
        {"id": "incident_3", "urgency": 0.5, "severity": 2},
    ]
    ids = [i["id"] for i in neg.order_by_urgency(incidents)]
    assert ids == ["incident_2", "incident_3", "incident_1"]


def test_order_by_urgency_severity_breaks_tie():
    incidents = [
        {"id": "incident_1", "urgency": 0.5, "severity": 1},
        {"id": "incident_2", "urgency": 0.5, "severity": 4},
    ]
    ids = [i["id"] for i in neg.order_by_urgency(incidents)]
    assert ids == ["incident_2", "incident_1"]


def test_order_by_urgency_does_not_modify_input():
    incidents = [
        {"id": "incident_1", "urgency": 0.1, "severity": 1},
        {"id": "incident_2", "urgency": 0.9, "severity": 1},
    ]
    before = list(incidents)
    neg.order_by_urgency(incidents)
    assert incidents == before