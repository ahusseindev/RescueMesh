"""Pure functions for scoring/negotiation. Agents CALL these; no state here.  OWNER: Communication & Negotiation
Formulas = Section 11 of the design doc."""

W_UTILITY = dict(w1=0.35, w2=0.30, w3=0.20, w4=0.15)
W_AWARD = dict(l1=0.7, l2=0.3)
W_HOSPITAL = dict(a1=0.4, a2=0.3, a3=0.2, a4=0.1)
DELTA = 0.15      # preemption threshold
ALPHA = 0.05      # urgency escalation / step

SEVERITY_WEIGHT = {4: 1.0, 3: 0.75, 2: 0.5, 1: 0.25}   # 4 = critical


def ambulance_utility(eta_norm, severity, equipment_match, opportunity_cost, w=W_UTILITY):
    return (w["w1"] * (1 - eta_norm) + w["w2"] * SEVERITY_WEIGHT[severity]
            + w["w3"] * equipment_match - w["w4"] * opportunity_cost)


def award_score(eta_norm, equipment_match, w=W_AWARD):
    return w["l1"] * (1 - eta_norm) + w["l2"] * equipment_match


def hospital_score(travel_norm, specialty_match, beds_available, capacity, congestion, w=W_HOSPITAL):
    return (w["a1"] * (1 - travel_norm) + w["a2"] * specialty_match
            + w["a3"] * (beds_available / max(capacity, 1)) - w["a4"] * congestion)


def urgency(severity, waiting_time, alpha=ALPHA):
    return severity + alpha * waiting_time


def should_preempt(new_utility, current_utility, on_scene_yet, delta=DELTA):
    return (not on_scene_yet) and (new_utility - current_utility > delta)


def _id_num(item_id):
    tail = str(item_id).split("_")[-1]
    return int(tail) if tail.isdigit() else 0


def resolve_double_award(awards):
    """Pick winning award: highest utility, then lowest ETA, then smallest numeric id."""
    if not awards:
        return None
    return max(awards, key=lambda a: (round(float(a["utility"]), 9), -float(a["eta"]), -_id_num(a["id"])))


def order_by_urgency(incidents):
    """Sort CFP/incident entries descending by urgency (and severity tie-breaker)."""
    return sorted(
        incidents,
        key=lambda inc: (float(inc.get("urgency", 0)), float(inc.get("severity", 0))),
        reverse=True,
    )
