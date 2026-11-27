"""The support lifecycle as an explicit state machine.

Every question moves through these states. A move that isn't in TRANSITIONS
is a bug and raises an error, so nothing (including an AI agent) can skip
human approval.

    submitted -> masked -> triaged -> [access_checked] -> [retrieved] -> drafted
              -> awaiting_approval -> approved -> resolved
                                   \\-> rejected -> escalated -> resolved
              (an approved escalation draft goes approved -> escalated)

Each transition writes one row to `events`. The dashboard timeline is just
that table, so the audit trail and the timeline can never disagree.
"""
from __future__ import annotations

from typing import Any

from .db import connect, dumps, now_iso

STATES = [
    "submitted", "masked", "triaged", "access_checked", "retrieved", "drafted",
    "awaiting_approval", "approved", "rejected", "escalated", "resolved",
]

TRANSITIONS: dict[str, set[str]] = {
    "submitted": {"masked"},
    "masked": {"triaged"},
    "triaged": {"access_checked", "retrieved", "drafted"},
    "access_checked": {"retrieved", "drafted"},
    "retrieved": {"drafted"},
    "drafted": {"awaiting_approval"},
    "awaiting_approval": {"approved", "rejected"},
    "approved": {"resolved", "escalated"},
    "rejected": {"escalated"},
    "escalated": {"resolved"},
    "resolved": set(),
}

TERMINAL = {"resolved"}


class IllegalTransition(Exception):
    pass


def log_event(question_id: str, actor: str, action: str, detail: dict[str, Any] | None = None,
              from_state: str | None = None, to_state: str | None = None) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO events (question_id, ts, from_state, to_state, actor, action, detail) VALUES (?,?,?,?,?,?,?)",
            (question_id, now_iso(), from_state, to_state, actor, action, dumps(detail or {})),
        )


def current_state(question_id: str) -> str:
    with connect() as conn:
        row = conn.execute("SELECT state FROM questions WHERE id=?", (question_id,)).fetchone()
    if row is None:
        raise KeyError(question_id)
    return row["state"]


def transition(question_id: str, to_state: str, actor: str, action: str,
               detail: dict[str, Any] | None = None) -> None:
    """Move a question to `to_state`, or raise IllegalTransition."""
    if to_state not in TRANSITIONS:
        raise IllegalTransition(f"unknown state {to_state!r}")
    from_state = current_state(question_id)
    if to_state not in TRANSITIONS[from_state]:
        raise IllegalTransition(f"{from_state} -> {to_state} is not allowed")
    with connect() as conn:
        conn.execute("UPDATE questions SET state=? WHERE id=?", (to_state, question_id))
        if to_state in TERMINAL:
            conn.execute("UPDATE questions SET closed_at=? WHERE id=?", (now_iso(), question_id))
    log_event(question_id, actor, action, detail, from_state, to_state)
