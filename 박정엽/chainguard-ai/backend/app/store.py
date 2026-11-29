import json
import sqlite3
import threading
from datetime import datetime, timezone


def now():
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path):
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.conn:
            self.conn.execute("CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, created TEXT, payload TEXT)")
            self.conn.execute("CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT, payload TEXT)")

    def save(self, case_id, payload):
        with self.lock, self.conn:
            self.conn.execute("INSERT INTO cases VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
                              (case_id, payload.get("created_at", now()), json.dumps(payload, ensure_ascii=False)))

    def get(self, case_id):
        with self.lock:
            row = self.conn.execute("SELECT payload FROM cases WHERE id=?", (case_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def list(self):
        with self.lock:
            rows = self.conn.execute("SELECT payload FROM cases ORDER BY created DESC LIMIT 100").fetchall()
        return [json.loads(row[0]) for row in rows]

    def event(self, case_id, node, kind, message, **details):
        payload = {"node": node, "kind": kind, "message": message, "at": now(), **details}
        with self.lock, self.conn:
            self.conn.execute("INSERT INTO events(case_id,payload) VALUES (?,?)", (case_id, json.dumps(payload, ensure_ascii=False)))

    def events(self, case_id):
        with self.lock:
            rows = self.conn.execute("SELECT seq,payload FROM events WHERE case_id=? ORDER BY seq", (case_id,)).fetchall()
        return [{"seq": row[0], **json.loads(row[1])} for row in rows]
