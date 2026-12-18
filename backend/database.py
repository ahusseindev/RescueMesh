"""SQLite logging of messages/events/results.  OWNER: Core"""
import csv
import json
import os
import sqlite3


def init_db(path="data/rescuemesh.db"):
    """Initialize SQLite database with messages, events, and results tables."""
    if path != ":memory:":
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
    con = sqlite3.connect(path, timeout=30.0, check_same_thread=False)
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute(
        "CREATE TABLE IF NOT EXISTS messages("
        "run_id INT DEFAULT 0, id TEXT, t INT, performative TEXT, sender TEXT, "
        "receiver TEXT, conv TEXT, content TEXT, PRIMARY KEY(run_id, id))"
    )
    con.execute(
        "CREATE TABLE IF NOT EXISTS events("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, t INT, type TEXT, payload TEXT)"
    )
    con.execute(
        "CREATE TABLE IF NOT EXISTS results("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, scenario TEXT, system TEXT, seed INT, "
        "avg_response_time REAL, avg_time_to_hospital REAL, critical_sla REAL, "
        "utilization REAL, hospital_overload_rate REAL, unserved_incidents INT, "
        "replanning_count INT, messages_per_incident REAL, summary_json TEXT)"
    )
    con.commit()
    return con


def log_messages(con, messages, run_id=0):
    """Insert only new messages into the messages table."""
    rows = []
    for m in messages:
        d = m.to_dict() if hasattr(m, "to_dict") else m
        rows.append((
            run_id,
            d["id"],
            d["time"],
            d["performative"],
            d["sender"],
            d["receiver"],
            d["conversation_id"],
            json.dumps(d.get("content", {})),
        ))
    con.executemany(
        "INSERT OR IGNORE INTO messages(run_id, id, t, performative, sender, receiver, conv, content) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    con.commit()


def log_event(con, event):
    """Log an injected or scenario event into the events table."""
    con.execute(
        "INSERT INTO events(t, type, payload) VALUES (?, ?, ?)",
        (event.get("t", 0), event.get("type", "unknown"), json.dumps(event)),
    )
    con.commit()


def save_result(con, scenario, system, seed, summary):
    """Save a simulation run summary into the results table."""
    con.execute(
        "INSERT INTO results("
        "scenario, system, seed, avg_response_time, avg_time_to_hospital, "
        "critical_sla, utilization, hospital_overload_rate, unserved_incidents, "
        "replanning_count, messages_per_incident, summary_json"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            scenario,
            system,
            seed,
            summary.get("avg_response_time"),
            summary.get("avg_time_to_hospital"),
            summary.get("critical_sla", summary.get("sla_rate")),
            summary.get("utilization"),
            summary.get("hospital_overload_rate"),
            summary.get("unserved_incidents", summary.get("unserved")),
            summary.get("replanning_count", summary.get("replans")),
            summary.get("messages_per_incident"),
            json.dumps(summary),
        ),
    )
    con.commit()


def export_results_csv(con, path):
    """Export logged messages to CSV and return the number of exported rows."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    cur = con.execute(
        "SELECT id, t, performative, sender, receiver, conv, content FROM messages ORDER BY rowid"
    )
    rows = cur.fetchall()
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "t", "performative", "sender", "receiver", "conv", "content"])
        writer.writerows(rows)
    return len(rows)


def get_results_grouped(con):
    """Return all saved results grouped by (scenario, system)."""
    cur = con.execute(
        "SELECT scenario, system, seed, avg_response_time, avg_time_to_hospital, "
        "critical_sla, utilization, hospital_overload_rate, unserved_incidents, "
        "replanning_count, messages_per_incident FROM results"
    )
    grouped = {}
    for row in cur.fetchall():
        key = f"{row[0]}::{row[1]}"
        grouped.setdefault(key, []).append({
            "scenario": row[0],
            "system": row[1],
            "seed": row[2],
            "avg_response_time": row[3],
            "avg_time_to_hospital": row[4],
            "critical_sla": row[5],
            "utilization": row[6],
            "hospital_overload_rate": row[7],
            "unserved_incidents": row[8],
            "replanning_count": row[9],
            "messages_per_incident": row[10],
        })
    return grouped


def compare_results(con):
    """Return average metrics grouped by scenario and system."""
    cur = con.execute(
        "SELECT scenario, system, COUNT(*), "
        "AVG(avg_response_time), AVG(avg_time_to_hospital), AVG(critical_sla), "
        "AVG(utilization), AVG(hospital_overload_rate), AVG(unserved_incidents), "
        "AVG(replanning_count), AVG(messages_per_incident) "
        "FROM results GROUP BY scenario, system"
    )
    out = []
    for row in cur.fetchall():
        out.append({
            "scenario": row[0],
            "system": row[1],
            "runs": row[2],
            "avg_response_time": row[3],
            "avg_time_to_hospital": row[4],
            "critical_sla": row[5],
            "utilization": row[6],
            "hospital_overload_rate": row[7],
            "unserved_incidents": row[8],
            "replanning_count": row[9],
            "messages_per_incident": row[10],
        })
    return out
