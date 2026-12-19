# RescueMesh Backend & Database

## Running the API
Before starting the API, install the project dependencies:
```bash
pip install -r requirements.txt
uvicorn backend.main:app --reload
```

## Endpoints
- `GET /health` — Health check
- `GET /state` — JSON-serializable `model.snapshot()`
- `POST /step` — Advance simulation by `{"steps": 1}`
- `POST /report` — Submit a new incident report
- `POST /event` — Inject a dynamic event (`road_closure` or `ambulance_failure`)
- `POST /reset` — Reset simulation (`run_id` increments to avoid message ID collisions)
- `GET /messages?since=0` — Fetch logged messages since step `since`
- `POST /results/save` — Save current run summary to SQLite
- `GET /results` — List results grouped by scenario and system
- `GET /results/compare` — Average metrics per scenario and system

## `curl` Examples

1. **Check state:**
```bash
curl http://127.0.0.1:8000/state
```

2. **Submit an incident report:**
```bash
curl -X POST http://127.0.0.1:8000/report \
  -H "Content-Type: application/json" \
  -d '{"location": 2, "type": "cardiac", "severity": 4, "victims": 1}'
```

3. **Advance 5 steps and fetch messages:**
```bash
curl -X POST http://127.0.0.1:8000/step \
  -H "Content-Type: application/json" \
  -d '{"steps": 5}'
curl "http://127.0.0.1:8000/messages?since=0"
```
