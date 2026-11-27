"""Escalation agent (deterministic): ticket proposals + holding replies."""
from __future__ import annotations

from typing import Any

HOLDING_REPLY = (
    "Thanks for reaching out. Your question needs a closer look from our support team, so we've "
    "passed it to a team member who will reply here. Please don't share passwords or access tokens in this thread."
)

REFUSAL_REPLY = (
    "Thanks for your message. We can't help with this request: support can only answer questions about your own "
    "team's participation, and confidential information (such as judges' notes or other teams' work) is never shared. "
    "If you have a question about building or submitting your entry, we're happy to help."
)

FEEDBACK_REPLY = (
    "Thank you for the feedback! We've recorded it and shared it with the challenge team. "
    "It helps us improve the challenge for everyone."
)


def ticket_proposal(kind: str, subject: str, masked_text: str, urgency: str, reasons: list[str],
                    context: dict[str, Any] | None = None) -> dict[str, Any]:
    lines = [f"Participant message (PII-masked):\n{masked_text}", "", "Why this was escalated:"]
    lines += [f"- {r}" for r in reasons]
    if context:
        lines += ["", "Already checked by ChallengeDesk:"] + [f"- {k}: {v}" for k, v in context.items()]
    if kind == "bug":
        lines += ["", "Ask for / verify: process name, run ID, exact error, expected vs actual, steps to reproduce."]
    return {"kind": kind, "title": f"[{kind}] {subject}"[:120], "summary": "\n".join(lines), "urgency": urgency}
