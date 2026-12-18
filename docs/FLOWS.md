# FLOWS — Interaction Protocols (Sequence Diagrams)

> Owner: **M1 — Communication & Negotiation**. Generated for the Phase-1 checklist.
> Read together with `docs/MESSAGE_SCHEMAS.md` (field contracts per performative).

## 1. Contract Net — Incident ↔ Ambulances

The incident is the *manager*, ambulances are *contractors*. No central dispatcher:
the incident evaluates bids with `award_score`, the ambulance decides with `ambulance_utility`.

```mermaid
sequenceDiagram
    autonumber
    participant I as Incident Agent
    participant A1 as Ambulance 1
    participant A2 as Ambulance 2
    participant A3 as Ambulance 3

    Note over I: new incident -> status Negotiating
    I->>A1: CALL_FOR_PROPOSALS (location, severity, deadline, round=1)
    I->>A2: CALL_FOR_PROPOSALS
    I->>A3: CALL_FOR_PROPOSALS
    par one bid per ambulance
        A1-->>I: PROPOSE (eta, utility, equipment)
        A2-->>I: REFUSE (reason=busy)
        A3-->>I: PROPOSE (eta, utility, equipment)
    end
    Note over I: deadline reached -> rank by award_score
    I->>A1: ACCEPT_PROPOSAL
    I->>A3: REJECT_PROPOSAL (reason=better_offer)
    A1-->>I: CONFIRM (eta)
    Note over I: status Assigned -> waiting STATUS_UPDATE
    A1-->>I: STATUS_UPDATE (OnScene)
    A1-->>I: STATUS_UPDATE (Delivered)
    Note over I: all victims delivered -> status Resolved
```

**Re-announce path:** if no bids arrive before `deadline`, the incident broadcasts a
new CFP with `round += 1`, `radius × 1.5` and a higher urgency
(`urgency = severity + alpha · waiting_time`).

## 2. Ambulance ↔ Hospital (bed negotiation)

The ambulance queries, scores with `hospital_score`, then requests a bed.
The hospital decides alone: accept, reject, or counter-offer (critical-only).

```mermaid
sequenceDiagram
    autonumber
    participant A as Ambulance Agent
    participant H1 as Hospital 1
    participant H2 as Hospital 2

    A->>H1: HOSPITAL_QUERY (severity, specialty_needed)
    A->>H2: HOSPITAL_QUERY
    H1-->>A: HOSPITAL_INFORM (free_beds, capacity, specialties, congestion)
    H2-->>A: HOSPITAL_INFORM
    Note over A: rank by hospital_score -> try best first
    A->>H1: BED_REQUEST (incident_id, severity, eta)
    H1-->>A: REJECT_BED (reason=full)
    A->>H2: BED_REQUEST
    H2-->>A: COUNTER_OFFER (condition=critical_only, hold_until)
    alt severity >= 3
        A-->>H2: ACCEPT (soft-lock hold_until = now+10)
    else
        Note over A: try next hospital / retry later
    end
    A->>H2: HANDOVER (incident_id, severity)
    Note over H2: reserved -> occupied
```

## 3. Traffic → Ambulances (road updates / replanning)

The traffic agent only *informs*; ambulances decide to replan locally
(threshold + cooldown, see Section 12 of the design doc).

```mermaid
sequenceDiagram
    autonumber
    participant T as Traffic Agent
    participant A1 as Ambulance (route uses edge)
    participant A2 as Ambulance (other)

    Note over T: road_closure event due / congestion update
    T->>A1: UPDATE_ROAD (edge, weight, closed=true, until)
    Note over A1: edge on my route -> replan (A*)
    A1->>A1: metrics.on_replan()
    Note over A1: should_replan(threshold=1.0, cooldown=3)
    opt change > 30% affects others
        T->>A2: UPDATE_ROAD (edge, weight, closed, until)
    end
    Note over T: reopen at start+duration
    T->>A1: UPDATE_ROAD (closed=false)
```

---

### Conflict resolution cheat-sheet (Phase 2)

| conflict | resolver | rule |
|---|---|---|
| two incidents ACCEPT the same ambulance | `negotiation.resolve_double_award` | higher utility → lower ETA → smaller incident id |
| ambulance EnRoute wants a better mission | `negotiation.should_preempt` | only if `Δutility > DELTA (0.15)` and not on scene |
| incident ordering under overload | `negotiation.order_by_urgency` | `severity + alpha · waiting_time`, highest first |
