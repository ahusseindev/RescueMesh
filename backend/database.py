"""SQLite logging of messages/events/results.  OWNER: Core"""
import sqlite3
def init_db(path="data/rescuemesh.db"):
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE IF NOT EXISTS messages(id TEXT, t INT, performative TEXT, sender TEXT, receiver TEXT, conv TEXT, content TEXT)")
    con.commit(); return con
