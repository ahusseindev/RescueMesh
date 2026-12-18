# Message content schemas

Generated from `communication/schemas.py` (run `python -m communication.schemas`).

## CALL_FOR_PROPOSALS

| field | type | required | meaning |
|---|---|---|---|
| `incident_id` | str | yes | id of the incident agent |
| `location` | int | yes | node of the incident |
| `severity` | int | yes | 1..4 |
| `victims` | int | yes | number of victims |
| `units_needed` | int | yes | ambulances still needed |
| `required_equipment` | str | yes | BLS | ALS |
| `deadline` | int | yes | step at which the round closes |
| `round` | int | yes | 1 for first CFP, +1 on every re-announce |

## PROPOSE

| field | type | required | meaning |
|---|---|---|---|
| `eta` | int/float | yes | estimated travel time from A* (current weights) |
| `utility` | int/float | yes | ambulance utility 0..1 |
| `equipment` | str | yes | BLS | ALS |

## REFUSE

| field | type | required | meaning |
|---|---|---|---|
| `reason` | str | yes | busy | far | higher_priority | equipment |

## ACCEPT_PROPOSAL

| field | type | required | meaning |
|---|---|---|---|
| `location` | int | yes | node of the incident |
| `severity` | int | yes | 1..4 |
| `incident_type` | str | no | optional: traffic | cardiac | burn | fracture |

## REJECT_PROPOSAL

| field | type | required | meaning |
|---|---|---|---|
| `reason` | str | no | optional: better_offer | enough_units |

## CONFIRM

| field | type | required | meaning |
|---|---|---|---|
| `eta` | int/float | yes | committed ETA |

## CANCEL

| field | type | required | meaning |
|---|---|---|---|
| `reason` | str | yes | conflict | preempted | failure |

## STATUS_UPDATE

| field | type | required | meaning |
|---|---|---|---|
| `status` | str | yes | EnRoute | OnScene | Transporting | Delivered | Resolved | Failed |
| `detail` | str | no | free text for the log |

## STATUS_BEACON

| field | type | required | meaning |
|---|---|---|---|
| `location` | int | yes | current node |
| `status` | str | yes | Idle | EnRoute | ... |

## UPDATE_ROAD

| field | type | required | meaning |
|---|---|---|---|
| `edge` | list/tuple | yes | [u, v] |
| `weight` | int/float | yes | new travel time of the edge |
| `closed` | bool | yes | True if the road is closed |
| `until` | int | no | step when it re-opens, if known |

## HOSPITAL_QUERY

| field | type | required | meaning |
|---|---|---|---|
| `severity` | int | yes | 1..4 |
| `specialty_needed` | str | yes | e.g. general | cardiac | burn | fracture |

## HOSPITAL_INFORM

| field | type | required | meaning |
|---|---|---|---|
| `free_beds` | int | yes |  |
| `capacity` | int | yes |  |
| `specialties` | list | yes | list of str |
| `congestion` | int/float | yes | 0..1 |

## BED_REQUEST

| field | type | required | meaning |
|---|---|---|---|
| `incident_id` | str | yes |  |
| `severity` | int | yes | 1..4 |
| `specialty_needed` | str | yes |  |
| `eta` | int/float | yes | ambulance travel time to this hospital |

## ACCEPT_BED

| field | type | required | meaning |
|---|---|---|---|
| `hold_until` | int | yes | soft-lock expiry step |

## REJECT_BED

| field | type | required | meaning |
|---|---|---|---|
| `reason` | str | yes | full | specialty | policy |

## COUNTER_OFFER

| field | type | required | meaning |
|---|---|---|---|
| `condition` | str | no | e.g. critical_only |
| `reason` | str | no | optional alias for condition |
| `hold_until` | int | no |  |

## HANDOVER

| field | type | required | meaning |
|---|---|---|---|
| `incident_id` | str | yes |  |
| `severity` | int | yes | 1..4 |
