"""Entry points used by the API: submit a question, and the human decisions."""
from __future__ import annotations

from typing import Any

from .db import connect, dumps, new_id, now_iso, row_to_dict
from .graph import run_pipeline
from .lifecycle import IllegalTransition, current_state, log_event, transition
from .tools.pii import mask_pii
from .tools.registry import ensure_registered, use_tool
from .tools.tickets import close_ticket


class WorkflowError(Exception):
    pass


def submit_question(email: str, subject: str, message: str) -> dict[str, Any]:
    ensure_registered()
    qid = new_id("Q")
    masked_subject, sub_pii = mask_pii(subject.strip())
    masked_text, pii = mask_pii(message.strip())
    pii = sub_pii + pii
    # Only masked text is ever stored or sent to a model. The submitter email is
    # kept in its own column because the access check needs it.
    with connect() as conn:
        conn.execute(
            "INSERT INTO questions (id, created_at, participant_email, subject, masked_text, pii_found, state) "
            "VALUES (?,?,?,?,?,?,?)",
            (qid, now_iso(), email.strip().lower(), masked_subject, masked_text, dumps(pii), "submitted"),
        )
    log_event(qid, "participant", "submitted", {"channel": "portal"}, None, "submitted")
    transition(qid, "masked", "pii_masker", "masked_pii", {"found": [p["kind"] for p in pii]})
    run_pipeline({"question_id": qid, "email": email.strip().lower(), "subject": masked_subject, "text": masked_text})
    return get_question(qid)  # type: ignore[return-value]


def _require_state(qid: str, state: str) -> None:
    s = current_state(qid)
    if s != state:
        raise WorkflowError(f"question is '{s}', expected '{state}'")


def approve(qid: str, reviewer: str, edited_reply: str | None = None) -> dict[str, Any]:
    ensure_registered()
    _require_state(qid, "awaiting_approval")
    q = get_question(qid)
    draft = q["draft"]
    body = (edited_reply or "").strip() or draft["reply"]
    edited = body != draft["reply"]
    transition(qid, "approved", f"human:{reviewer}", "approved", {"edited": edited})
    use_tool("approval_workflow", "post_reply", qid, question_id=qid, body=body, author=f"support:{reviewer}",
             citations=draft.get("citations") if not edited else [])
    log_event(qid, "approval_workflow", "reply_posted", {"edited": edited})
    if edited:
        with connect() as conn:
            draft["human_edit"] = {"reviewer": reviewer, "final_reply": body}
            conn.execute("UPDATE questions SET draft=? WHERE id=?", (dumps(draft), qid))
    ticket = draft.get("ticket")
    if ticket:
        t = use_tool("approval_workflow", "create_ticket", qid, question_id=qid, kind=ticket["kind"],
                     title=ticket["title"], summary=ticket["summary"], urgency=ticket["urgency"])
        transition(qid, "escalated", "approval_workflow", "ticket_created", {"ticket": t["id"], "kind": t["kind"]})
    else:
        transition(qid, "resolved", "approval_workflow", "resolved_by_reply")
    return get_question(qid)  # type: ignore[return-value]


def reject(qid: str, reviewer: str, reason: str) -> dict[str, Any]:
    ensure_registered()
    _require_state(qid, "awaiting_approval")
    if not reason.strip():
        raise WorkflowError("a reason is required to reject a draft")
    q = get_question(qid)
    transition(qid, "rejected", f"human:{reviewer}", "rejected", {"reason": reason})
    summary = (f"Draft rejected by {reviewer}: {reason}\n\nParticipant message (PII-masked):\n{q['masked_text']}\n\n"
               f"Rejected draft:\n{q['draft']['reply']}")
    t = use_tool("approval_workflow", "create_ticket", qid, question_id=qid, kind="support",
                 title=f"[review] {q['subject']}", summary=summary, urgency=q.get("urgency") or "medium")
    transition(qid, "escalated", "approval_workflow", "ticket_created", {"ticket": t["id"], "kind": "support"})
    return get_question(qid)  # type: ignore[return-value]


def human_reply(qid: str, reviewer: str, body: str) -> dict[str, Any]:
    ensure_registered()
    if current_state(qid) not in ("escalated",):
        raise WorkflowError("direct replies are only for escalated questions; approve or reject the draft instead")
    use_tool("approval_workflow", "post_reply", qid, question_id=qid, body=body.strip(), author=f"support:{reviewer}")
    log_event(qid, f"human:{reviewer}", "reply_posted", {"direct": True})
    return get_question(qid)  # type: ignore[return-value]


def close_ticket_and_resolve(ticket_id: str, reviewer: str) -> dict[str, Any]:
    t = close_ticket(ticket_id)
    if t is None:
        raise WorkflowError("ticket not found")
    qid = t["question_id"]
    log_event(qid, f"human:{reviewer}", "ticket_closed", {"ticket": ticket_id})
    with connect() as conn:
        still_open = conn.execute("SELECT COUNT(*) c FROM tickets WHERE question_id=? AND status='open'", (qid,)).fetchone()["c"]
    if still_open == 0 and current_state(qid) == "escalated":
        transition(qid, "resolved", f"human:{reviewer}", "resolved_after_ticket")
    return t


# ----------------------------------------------------------------- reads
def get_question(qid: str) -> dict[str, Any] | None:
    with connect() as conn:
        q = row_to_dict(conn.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone())
        if q is None:
            return None
        q["events"] = [row_to_dict(r) for r in conn.execute("SELECT * FROM events WHERE question_id=? ORDER BY id", (qid,))]
        q["replies"] = [row_to_dict(r) for r in conn.execute("SELECT * FROM replies WHERE question_id=? ORDER BY id", (qid,))]
        q["tickets"] = [row_to_dict(r) for r in conn.execute("SELECT * FROM tickets WHERE question_id=? ORDER BY created_at", (qid,))]
    return q


def list_questions(state: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT id, created_at, participant_email, subject, state, category, urgency, outcome, flags FROM questions"
    args: tuple = ()
    if state:
        sql += " WHERE state=?"
        args = (state,)
    sql += " ORDER BY created_at DESC, rowid DESC"
    with connect() as conn:
        return [row_to_dict(r) for r in conn.execute(sql, args)]  # type: ignore[misc]


def participant_questions(email: str) -> list[dict[str, Any]]:
    """What a participant may see: their own questions and the replies posted to them. No drafts, no internals."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, created_at, subject, masked_text, state FROM questions WHERE participant_email=? ORDER BY created_at DESC, rowid DESC",
            (email.strip().lower(),),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["status"] = "answered" if d["state"] in ("resolved",) else ("with support team" if d["state"] == "escalated" else "in review")
            d["replies"] = [{"created_at": x["created_at"], "body": x["body"]} for x in conn.execute(
                "SELECT created_at, body FROM replies WHERE question_id=? ORDER BY id", (d["id"],))]
            del d["state"]
            out.append(d)
    return out


__all__ = ["submit_question", "approve", "reject", "human_reply", "close_ticket_and_resolve", "get_question",
           "list_questions", "participant_questions", "WorkflowError", "IllegalTransition"]
