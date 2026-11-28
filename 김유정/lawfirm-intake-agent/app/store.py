"""회원(고객·변호사)과 상담 기록 저장소 (SQLite).

- 고객: 로그인은 선택. 로그인하면 자기 상담 기록을 다시 볼 수 있다(비회원도 상담 가능).
- 변호사: 로그인 필수. 검토 대기 사건, 사건 브리프(내부 자료 포함)는 변호사만 볼 수 있다.
- 비밀번호는 PBKDF2-SHA256(20만 회) + 사용자별 salt 로 저장한다. 평문 저장 안 함.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

from . import config, rules

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None

DEMO_PASSWORD = "demo1234"


def _now() -> str:
    return datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d %H:%M")


def _db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(str(config.DB_PATH), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _init(_conn)
    return _conn


def _init(c: sqlite3.Connection) -> None:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        username TEXT PRIMARY KEY, pw_hash TEXT NOT NULL, salt TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('client','lawyer')),
        display_name TEXT NOT NULL, lawyer_id TEXT, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS consultations (
        id TEXT PRIMARY KEY, username TEXT, created_at TEXT, updated_at TEXT,
        status TEXT, title TEXT, field_label TEXT, risk_level TEXT,
        lawyer_id TEXT, lawyer_name TEXT, final_status TEXT,
        pending_json TEXT, state_json TEXT);
    """)
    # 데모 계정: 변호사 8명(lawyers.json 과 연결) + 고객 1명
    if not c.execute("SELECT 1 FROM users LIMIT 1").fetchone():
        for l in rules.load_json("internal/lawyers.json"):
            _insert_user(c, l["id"].lower(), DEMO_PASSWORD, "lawyer", f"{l['name']} {l['title']}", l["id"])
        _insert_user(c, "client1", DEMO_PASSWORD, "client", "데모 고객", None)
    c.commit()


# ---------------------------------------------------------------- 인증
def _hash(pw: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000).hex()


def _insert_user(c, username, pw, role, display, lawyer_id):
    salt = secrets.token_hex(16)
    c.execute("INSERT INTO users VALUES (?,?,?,?,?,?,?)",
              (username, _hash(pw, salt), salt, role, display, lawyer_id, _now()))


def authenticate(username: str, pw: str, role: str) -> dict | None:
    row = _db().execute("SELECT * FROM users WHERE username=? AND role=?", (username.strip().lower(), role)).fetchone()
    if not row or not hmac.compare_digest(row["pw_hash"], _hash(pw, row["salt"])):
        return None
    return {k: row[k] for k in ("username", "role", "display_name", "lawyer_id")}


def signup_client(username: str, pw: str, display: str) -> tuple[bool, str]:
    username = username.strip().lower()
    if len(username) < 4 or not username.isalnum():
        return False, "아이디는 영문·숫자 4자 이상이어야 합니다."
    if len(pw) < 8:
        return False, "비밀번호는 8자 이상이어야 합니다."
    with _lock:
        c = _db()
        if c.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            return False, "이미 사용 중인 아이디입니다."
        _insert_user(c, username, pw, "client", display.strip() or username, None)
        c.commit()
    return True, "가입되었습니다. 로그인해 주세요."


# ---------------------------------------------------------------- 상담 기록
def _status(state: dict, pending: dict) -> str:
    if pending.get("type") == "ask_client":
        return "추가 정보 요청"
    if pending.get("type") == "human_review":
        return "변호사 검토 대기"
    return {"answered": "안내 완료", "answered_redacted": "안내 완료", "escalated_to_lawyer": "변호사 직접 연락",
            "declined_by_lawyer": "수임 불가", "conflict_declined": "수임 불가",
            "out_of_scope": "전문 그룹 연결"}.get(state.get("final_status", ""), "진행 중")


def save(tid: str, username: str | None, state: dict, pending: dict) -> None:
    clean = {k: v for k, v in state.items() if not k.startswith("__")}
    lw = clean.get("assigned_lawyer") or {}
    title = (clean.get("client_input") or "")[:40]
    row = (tid, username, _now(), _now(), _status(clean, pending), title, clean.get("field_label"),
           (clean.get("risk") or {}).get("level"), lw.get("id"), lw.get("name"), clean.get("final_status"),
           json.dumps(pending, ensure_ascii=False, default=str), json.dumps(clean, ensure_ascii=False, default=str))
    with _lock:
        c = _db()
        exists = c.execute("SELECT created_at, username FROM consultations WHERE id=?", (tid,)).fetchone()
        if exists:
            c.execute("""UPDATE consultations SET username=COALESCE(username, ?), updated_at=?, status=?, title=?,
                         field_label=?, risk_level=?, lawyer_id=?, lawyer_name=?, final_status=?, pending_json=?,
                         state_json=? WHERE id=?""", (row[1], *row[3:], tid))
        else:
            c.execute("INSERT INTO consultations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", row)
        c.commit()


def _row(r) -> dict:
    d = dict(r)
    d["pending"] = json.loads(d.pop("pending_json") or "{}")
    d["state"] = json.loads(d.pop("state_json") or "{}")
    return d


def get(tid: str) -> dict | None:
    r = _db().execute("SELECT * FROM consultations WHERE id=?", (tid,)).fetchone()
    return _row(r) if r else None


def list_for_client(username: str) -> list[dict]:
    rs = _db().execute("SELECT * FROM consultations WHERE username=? ORDER BY updated_at DESC", (username,)).fetchall()
    return [_row(r) for r in rs]


def list_for_lawyer() -> list[dict]:
    rs = _db().execute("SELECT * FROM consultations ORDER BY "
                       "CASE status WHEN '변호사 검토 대기' THEN 0 ELSE 1 END, updated_at DESC").fetchall()
    return [_row(r) for r in rs]
