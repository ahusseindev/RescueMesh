"""Content schema for EVERY performative.  OWNER: Communication & Negotiation
This is the contract between agents: if you send a message, its `content` must match this file.
The Bus validates on send (strict mode) so mismatches fail loudly during development.

Field spec:  name -> (types, required, description)
Common value domains:
  node        : int (node id in CityGraph)
  edge        : [u, v] list of two node ids
  severity    : int 1..4   (4 = critical)
  equipment   : "BLS" | "ALS"
  time        : int (simulation step)
"""
from .message import Performative as P

NUM = (int, float)

SCHEMAS = {
    # ---- Contract Net: Incident -> Ambulances
    P.CALL_FOR_PROPOSALS: {
        "incident_id":        ((str,), True,  "id of the incident agent"),
        "location":           ((int,), True,  "node of the incident"),
        "severity":           ((int,), True,  "1..4"),
        "victims":            ((int,), True,  "number of victims"),
        "units_needed":       ((int,), True,  "ambulances still needed"),
        "required_equipment": ((str,), True,  "BLS | ALS"),
        "deadline":           ((int,), True,  "step at which the round closes"),
        "round":              ((int,), True,  "1 for first CFP, +1 on every re-announce"),
    },
    # ---- Ambulance -> Incident
    P.PROPOSE: {
        "eta":       (NUM,   True, "estimated travel time from A* (current weights)"),
        "utility":   (NUM,   True, "ambulance utility 0..1"),
        "equipment": ((str,), True, "BLS | ALS"),
    },
    P.REFUSE: {
        "reason": ((str,), True, "busy | far | higher_priority | equipment"),
    },
    # ---- Incident -> Ambulance
    P.ACCEPT_PROPOSAL: {
        "location":      ((int,), True,  "node of the incident"),
        "severity":      ((int,), True,  "1..4"),
        "incident_type": ((str,), False, "optional: traffic | cardiac | burn | fracture"),
    },
    P.REJECT_PROPOSAL: {
        "reason": ((str,), False, "optional: better_offer | enough_units"),
    },
    # ---- Ambulance -> Incident
    P.CONFIRM: {
        "eta": (NUM, True, "committed ETA"),
    },
    P.CANCEL: {
        "reason": ((str,), True, "conflict | preempted | failure"),
    },
    # ---- both directions (ambulance reports progress / incident informs)
    P.STATUS_UPDATE: {
        "status": ((str,), True, "EnRoute | OnScene | Transporting | Delivered | Resolved | Failed"),
        "detail": ((str,), False, "free text for the log"),
    },
    # ---- Ambulance -> nearby Ambulances (local)
    P.STATUS_BEACON: {
        "location": ((int,), True, "current node"),
        "status":   ((str,), True, "Idle | EnRoute | ..."),
    },
    # ---- Traffic -> Ambulances
    P.UPDATE_ROAD: {
        "edge":   ((list, tuple), True,  "[u, v]"),
        "weight": (NUM,           True,  "new travel time of the edge"),
        "closed": ((bool,),       True,  "True if the road is closed"),
        "until":  ((int,),        False, "step when it re-opens, if known"),
    },
    # ---- Ambulance <-> Hospital
    P.HOSPITAL_QUERY: {
        "severity":         ((int,), True, "1..4"),
        "specialty_needed": ((str,), True, "e.g. general | cardiac | burn | fracture"),
    },
    P.HOSPITAL_INFORM: {
        "free_beds":   ((int,),  True, ""),
        "capacity":    ((int,),  True, ""),
        "specialties": ((list,), True, "list of str"),
        "congestion":  (NUM,     True, "0..1"),
    },
    P.BED_REQUEST: {
        "incident_id":      ((str,), True, ""),
        "severity":         ((int,), True, "1..4"),
        "specialty_needed": ((str,), True, ""),
        "eta":              (NUM,    True, "ambulance travel time to this hospital"),
    },
    P.ACCEPT_BED:  {"hold_until": ((int,), True, "soft-lock expiry step")},
    P.REJECT_BED:  {"reason": ((str,), True, "full | specialty | policy")},
    P.COUNTER_OFFER: {
        "condition": ((str,), False, "e.g. critical_only"),
        "reason": ((str,), False, "optional alias for condition"),
        "hold_until": ((int,), False, ""),
    },
    P.HANDOVER: {
        "incident_id": ((str,), True, ""),
        "severity":    ((int,), True, "1..4"),
    },
}


def validate_content(performative, content):
    """Return a list of error strings (empty list = valid)."""
    spec = SCHEMAS.get(performative)
    if spec is None:
        return [f"no schema for {performative}"]
    errs = []
    for name, (types, required, _) in spec.items():
        if name not in content:
            if required:
                errs.append(f"missing field '{name}'")
            continue
        v = content[name]
        # bool is an int subclass: only accept it where bool is explicitly allowed
        if isinstance(v, bool) and bool not in types:
            errs.append(f"field '{name}' must be {types}, got bool")
        elif not isinstance(v, types):
            errs.append(f"field '{name}' must be {[t.__name__ for t in types]}, got {type(v).__name__}")
    for name in content:
        if name not in spec:
            errs.append(f"unknown field '{name}'")
    return errs


def schema_markdown():
    out = ["# Message content schemas", "",
           "Generated from `communication/schemas.py` (run `python -m communication.schemas`).", ""]
    for perf, spec in SCHEMAS.items():
        out += [f"## {perf.value}", "", "| field | type | required | meaning |", "|---|---|---|---|"]
        for n, (types, req, desc) in spec.items():
            out.append(f"| `{n}` | {'/'.join(t.__name__ for t in types)} | {'yes' if req else 'no'} | {desc} |")
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    import pathlib
    p = pathlib.Path(__file__).resolve().parents[1] / "docs" / "MESSAGE_SCHEMAS.md"
    p.write_text(schema_markdown(), encoding="utf-8")
    print("wrote", p)
