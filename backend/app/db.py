"""SQLite storage. Plain sqlite3 on purpose: easy to read, nothing hidden.

Tables
------
participants : the simulated challenge registry (who registered, who has access)
questions    : one row per participant question, with its current lifecycle state
events       : every state change / action, i.e. the audit trail + timeline
tickets      : escalations and provisioning requests (local "Jira")
replies      : messages posted back to the participant after human approval
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS participants (
    email TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    team TEXT NOT NULL,
    registered INTEGER NOT NULL,
    access_provisioned INTEGER NOT NULL,
    environment TEXT,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS questions (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    participant_email TEXT NOT NULL,
    subject TEXT NOT NULL,
    masked_text TEXT NOT NULL,
    pii_found TEXT NOT NULL DEFAULT '[]',
    state TEXT NOT NULL,
    category TEXT,
    urgency TEXT,
    triage TEXT,
    retrieval TEXT,
    access TEXT,
    draft TEXT,
    flags TEXT NOT NULL DEFAULT '[]',
    outcome TEXT,
    first_response_at TEXT,
    closed_at TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id TEXT NOT NULL,
    ts TEXT NOT NULL,
    from_state TEXT,
    to_state TEXT,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS tickets (
    id TEXT PRIMARY KEY,
    question_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    priority TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open'
);
CREATE TABLE IF NOT EXISTS replies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    author TEXT NOT NULL,
    body TEXT NOT NULL,
    citations TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_events_q ON events(question_id);
"""

JSON_COLUMNS = {"pii_found", "triage", "retrieval", "access", "draft", "flags", "detail", "citations"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
    seed_participants()


def seed_participants() -> None:
    path = Path(settings.seed_file)
    if not path.exists():
        return
    rows = json.loads(path.read_text(encoding="utf-8"))
    with connect() as conn:
        for r in rows:
            conn.execute(
                "INSERT OR IGNORE INTO participants VALUES (?,?,?,?,?,?,?)",
                (r["email"].lower(), r["name"], r["team"], int(r["registered"]),
                 int(r["access_provisioned"]), r.get("environment"), r["status"]),
            )


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out = dict(row)
    for k in JSON_COLUMNS & out.keys():
        if out[k] is not None:
            out[k] = json.loads(out[k])
    return out


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)
