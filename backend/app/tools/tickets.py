"""Deterministic ticket creation (a local stand-in for Jira).

The AI may *propose* a ticket inside a draft; the ticket is only created
when a human approves. That rule lives in app/workflow.py.
"""
from __future__ import annotations

from typing import Any

from ..db import connect, new_id, now_iso, row_to_dict

PRIORITY_BY_URGENCY = {"high": "P1", "medium": "P2", "low": "P3"}


def create_ticket(question_id: str, kind: str, title: str, summary: str, urgency: str = "medium") -> dict[str, Any]:
    ticket_id = new_id("TKT")
    priority = PRIORITY_BY_URGENCY.get(urgency, "P2")
    with connect() as conn:
        conn.execute(
            "INSERT INTO tickets (id, question_id, created_at, kind, title, summary, priority, status) VALUES (?,?,?,?,?,?,?,?)",
            (ticket_id, question_id, now_iso(), kind, title[:120], summary, priority, "open"),
        )
    return {"id": ticket_id, "kind": kind, "priority": priority, "title": title[:120]}


def close_ticket(ticket_id: str) -> dict[str, Any] | None:
    with connect() as conn:
        conn.execute("UPDATE tickets SET status='closed' WHERE id=?", (ticket_id,))
        return row_to_dict(conn.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone())


def list_tickets() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM tickets ORDER BY created_at DESC").fetchall()
    return [row_to_dict(r) for r in rows]  # type: ignore[misc]
