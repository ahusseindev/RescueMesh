from fastapi.testclient import TestClient

from backend.main import app
from backend.database import init_db, log_messages, save_result, export_results_csv
from tests.stubs import make_model, fake_cfp

client = TestClient(app)


def test_health_and_state():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True}

    r = client.get("/state")
    assert r.status_code == 200
    data = r.json()
    assert "time" in data
    assert "ambulances" in data
    assert "hospitals" in data


def test_step_report_reset_messages_event():
    r = client.post("/reset", json={"scenario": "S1_low_load"})
    assert r.status_code == 200
    assert r.json()["time"] == 0

    r = client.post("/report", json={"location": 0, "type": "traffic", "severity": 3, "victims": 2})
    assert r.status_code == 200
    assert "id" in r.json()

    r = client.post("/event", json={"type": "road_closure", "edge": [0, 1], "duration": 10})
    assert r.status_code == 200
    assert r.json()["ok"] is True

    r = client.post("/step", json={"steps": 3})
    assert r.status_code == 200
    assert r.json()["time"] == 3

    r = client.get("/messages?since=0")
    assert r.status_code == 200
    assert isinstance(r.json(), list)

    r = client.post("/results/save?scenario=S1_low_load&system=RescueMesh")
    assert r.status_code == 200

    r = client.get("/results")
    assert r.status_code == 200
    assert "S1_low_load::RescueMesh" in r.json()

    r = client.get("/results/compare")
    assert r.status_code == 200
    assert len(r.json()) >= 1


def test_export_results_csv_matches_bus_log(tmp_path):
    m = make_model()
    fake_cfp(m, m.ambulances[0].id)
    con = init_db(":memory:")
    log_messages(con, m.bus.log)
    log_messages(con, m.bus.log)  # should not duplicate
    csv_path = tmp_path / "messages.csv"
    count = export_results_csv(con, str(csv_path))
    assert count == len(m.bus.log)


def test_360_inserts_no_database_locked(tmp_path):
    db_path = tmp_path / "perf.db"
    con = init_db(str(db_path))
    summary = {
        "avg_response_time": 4.2,
        "avg_time_to_hospital": 9.1,
        "critical_sla": 0.9,
        "utilization": 0.5,
        "hospital_overload_rate": 0.0,
        "unserved_incidents": 0,
        "replanning_count": 1,
        "messages_per_incident": 6.0,
    }
    for i in range(360):
        save_result(con, f"S{(i % 6) + 1}", "RescueMesh" if i % 2 == 0 else "Baseline", i, summary)
    rows = con.execute("SELECT COUNT(*) FROM results").fetchone()[0]
    assert rows == 360
