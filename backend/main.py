"""FastAPI engine (optional if Streamlit calls the model directly).  OWNER: UI / Core"""
from typing import Any, Dict, Optional
from fastapi import FastAPI
from pydantic import BaseModel

from simulation.model import RescueModel
from simulation.scenarios import SCENARIOS
from backend.database import (
    init_db,
    log_messages,
    log_event,
    save_result,
    get_results_grouped,
    compare_results,
)

app = FastAPI(title="RescueMesh")

_model = RescueModel(SCENARIOS["S1_low_load"])
_db = init_db(":memory:")
_run_id = 0
_last_logged_idx = 0


def _to_jsonable(obj: Any) -> Any:
    """Recursively convert tuples and sets into JSON-serializable lists."""
    if isinstance(obj, dict):
        return {k: _to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_jsonable(v) for v in obj]
    if isinstance(obj, set):
        return [_to_jsonable(v) for v in sorted(obj, key=str)]
    return obj


class StepRequest(BaseModel):
    steps: int = 1


class ReportRequest(BaseModel):
    location: int
    type: str = "traffic"
    severity: int = 2
    victims: int = 1


class ResetRequest(BaseModel):
    scenario: Optional[str] = None
    cfg: Optional[Dict[str, Any]] = None


class EventRequest(BaseModel):
    type: str
    edge: Optional[list] = None
    duration: Optional[int] = None
    ambulance_id: Optional[str] = None


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/state")
def get_state():
    return _to_jsonable(_model.snapshot())


@app.post("/step")
def post_step(req: Optional[StepRequest] = None):
    global _last_logged_idx
    steps = req.steps if req else 1
    for _ in range(steps):
        _model.step()
    new_msgs = _model.bus.log[_last_logged_idx:]
    if new_msgs:
        log_messages(_db, new_msgs, run_id=_run_id)
        _last_logged_idx = len(_model.bus.log)
    return _to_jsonable(_model.snapshot())


@app.post("/report")
def post_report(req: ReportRequest):
    inc = _model.submit_report(req.model_dump())
    return {"id": inc.id, "status": inc.state.get("status")}


@app.post("/reset")
def post_reset(req: Optional[ResetRequest] = None):
    global _run_id, _last_logged_idx
    cfg = None
    if req and req.cfg:
        cfg = req.cfg
    elif req and req.scenario and req.scenario in SCENARIOS:
        cfg = SCENARIOS[req.scenario]
    _model.reset(cfg)
    _run_id += 1
    _last_logged_idx = 0
    return {"ok": True, "time": _model.time, "run_id": _run_id}


@app.get("/messages")
def get_messages(since: int = 0):
    return _to_jsonable(_model.messages(since=since))


@app.post("/event")
def post_event(req: EventRequest):
    ev = _model.inject_event(req.model_dump(exclude_none=True))
    log_event(_db, ev)
    return {"ok": True, "event": ev}


@app.post("/results/save")
def post_save_result(scenario: str = "S1_low_load", system: str = "RescueMesh"):
    summary = _model.metrics.summary(_model)
    save_result(_db, scenario, system, _model.cfg.get("seed", 0), summary)
    return {"ok": True}


@app.get("/results")
def get_results():
    return get_results_grouped(_db)


@app.get("/results/compare")
def get_results_compare():
    return compare_results(_db)
