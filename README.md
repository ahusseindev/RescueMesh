# RescueMesh — Autonomous Multi-Agent Emergency Response

Decentralized multi-agent simulation for urban emergency dispatch combining FIPA-ACL Contract Net negotiation, A* routing (`networkx.astar_path`), dynamic road-closure replanning, and hospital bed/specialty coordination.

> **Simulation Engine Note:** `RescueModel` (`simulation/model.py`) is a lightweight custom discrete-step simulation engine inspired by AgentPy's model/agent lifecycle (no external `agentpy` dependency required).

## Quick Setup (2 Commands After Clone)
```bash
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt && python -m pytest -q
```
*(On Linux/macOS use `source .venv/bin/activate`.)*

## Project Structure
- `agents/` — `BaseAgent`, `IncidentAgent` (Contract Net initiator), `AmbulanceAgent` + `MotionMixin` (utility bidding, `resolve_double_award`, `order_by_urgency`, A* movement), `HospitalAgent` (bed reservation & specialty matching), `TrafficAgent` (congestion, closures, on-route-first `UPDATE_ROAD`).
- `communication/` — FIPA-ACL `Message`, `MessageBus` (radius broadcast, `drop_prob`/`delay_steps`), strict `schemas.py`, utility & preemption rules (`negotiation.py`).
- `environment/` — Connected `CityGraph` grid (`travel_time`, `close_edge`, `open_edge`) and deterministic `IncidentGenerator`.
- `planning/` — True A* shortest-path & rerouting (`nx.astar_path` with Euclidean heuristic).
- `simulation/` — `RescueModel` lifecycle/invariants (`model.py`), metrics hooks (`metrics.py`), scenarios `S1`–`S6` (`scenarios.py`).
- `baseline/` — Centralized FIFO benchmark dispatcher (`centralized.py`).
- `backend/` — FastAPI endpoints (`main.py`) + WAL-mode SQLite persistence (`database.py`).
- `ui/` — 5-tab Streamlit + Plotly dashboard (`app.py`: Map, Log, Explain, Report, Results).
- `scripts/` — Experiment runner (`run_experiments.py`) and CSV-driven doc generator (`analyze_results.py`).
- `tools/` & `tests/` — Log protocol checker (`tools/log_report.py`) and full unit/integration/backend/robustness test suite.
- `report/` & `docs/` — Final technical report ([report/report.md](report/report.md)), reproducible experiment tables ([docs/results.md](docs/results.md)), and walkthroughs ([docs/DEMO.md](docs/DEMO.md), [docs/BACKEND.md](docs/BACKEND.md)).

## Reproducing Experiments & Charts
Run all 6 scenarios × 30 seeds, ablation, radius study, `ROUND_LENGTH` sweep, and S2 robustness in one command:
```bash
python scripts/run_experiments.py --scenario all --seeds 30
```
This writes CSVs to `data/results/*.csv`, generates interactive Plotly HTML charts in `data/results/*.html` (git-ignored to keep repository size small), and automatically updates [docs/results.md](docs/results.md) and the results sections in [report/report.md](report/report.md) via `scripts/analyze_results.py`.

## Running the UI & Backend
- **Interactive UI (Streamlit):**
  ```bash
  streamlit run ui/app.py
  ```
- **FastAPI Backend:**
  ```bash
  uvicorn backend.main:app --reload
  ```
  See [docs/DEMO.md](docs/DEMO.md) for the live demo script and [docs/BACKEND.md](docs/BACKEND.md) for API endpoints.

## Documentation Links
- [Final Technical Report](report/report.md)
- [Experiment Results & Statistical Tables](docs/results.md)
- [Demo Walkthrough](docs/DEMO.md)
- [FIPA-ACL Message Schemas](docs/MESSAGE_SCHEMAS.md) & [Protocol Flows](docs/FLOWS.md)
