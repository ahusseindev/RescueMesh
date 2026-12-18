# RescueMesh — Demo Guide & Walkthrough

## Prerequisites
```bash
.venv\Scripts\activate
```

## Part 1: FastAPI Backend Demo (30 sec)
1. Start the API server:
   ```bash
   uvicorn backend.main:app --reload
   ```
2. Verify health & advance simulation:
   ```bash
   curl http://127.0.0.1:8000/health
   curl -X POST http://127.0.0.1:8000/report -H "Content-Type: application/json" -d "{\"location\": 2, \"type\": \"cardiac\", \"severity\": 4, \"victims\": 1}"
   curl -X POST http://127.0.0.1:8000/step -H "Content-Type: application/json" -d "{\"steps\": 5}"
   curl "http://127.0.0.1:8000/messages?since=0"
   ```

## Part 2: Interactive Streamlit UI Demo (2 min)
1. Launch the dashboard:
   ```bash
   streamlit run ui/app.py
   ```
2. **0:00–0:30 — Live Map & KPIs (`S1_low_load`)**:
   - Uncheck `Use fake data` (or start with fake data for layout preview), click **Step** and **Run 10 steps**.
   - Show the KPI bar, green/yellow/red congestion roads, dashed closed roads, hospital crosses, incident stars, ambulance triangles, and planned routes.
3. **0:30–1:10 — Road Closure & Dynamic Replanning**:
   - In **Events**, select an edge and click **Close road** (or switch to `S3_road_closures` + **Reset**), then run 10 steps and use the **Replay** slider in the sidebar.
4. **1:10–1:40 — Log & Decision Explanation**:
   - Open **Log** tab (presets: `Contract Net`, `Hospital`, `Road`, `Status` + conversation/agent filters).
   - Open **Explain** tab to show the winner banner, `award_table`, refusals, and hospital responses.
5. **1:40–2:00 — Report Form & 30-Seed Results**:
   - Open **Report** tab to submit a live incident.
   - Open **Results** tab to inspect the 30-seed RescueMesh vs. Baseline comparison and download summary CSV.
