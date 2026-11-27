"""Small deterministic actions used by the approval workflow."""
from __future__ import annotations

from typing import Any

from .db import connect, dumps, now_iso


def post_reply(question_id: str, body: str, author: str, citations: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    ts = now_iso()
    with connect() as conn:
        conn.execute(
            "INSERT INTO replies (question_id, created_at, author, body, citations) VALUES (?,?,?,?,?)",
            (question_id, ts, author, body, dumps(citations or [])),
        )
        conn.execute(
            "UPDATE questions SET first_response_at=COALESCE(first_response_at, ?) WHERE id=?",
            (ts, question_id),
        )
    return {"question_id": question_id, "created_at": ts}
