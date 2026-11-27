"""Deterministic access check against the (simulated) participant registry.

Security rule: we look up ONLY the email the question was submitted from --
never an email written inside the message text. Otherwise anyone could type
"check access for priya@..." and learn about another team.
"""
from __future__ import annotations

from typing import Any

from ..db import connect, row_to_dict


def check_access(participant_email: str) -> dict[str, Any]:
    email = participant_email.strip().lower()
    with connect() as conn:
        row = row_to_dict(conn.execute("SELECT * FROM participants WHERE email=?", (email,)).fetchone())

    if row is None:
        return {
            "found": False,
            "diagnosis": "not_registered",
            "action": "ask_to_register",
            "needs_ticket": False,
            "summary": "No registration found for this email.",
        }
    if not row["registered"]:
        return {
            "found": True, "team": row["team"], "diagnosis": "registration_pending",
            "action": "ask_to_complete_registration", "needs_ticket": False,
            "summary": f"{row['team']}: registration started but not completed.",
        }
    if not row["access_provisioned"]:
        return {
            "found": True, "team": row["team"], "diagnosis": "needs_provisioning",
            "action": "create_provisioning_ticket", "needs_ticket": True,
            "summary": f"{row['team']}: registered, but build-environment access not provisioned yet.",
        }
    if row["status"] == "suspended":
        return {
            "found": True, "team": row["team"], "diagnosis": "suspended",
            "action": "escalate_to_human", "needs_ticket": True,
            "summary": f"{row['team']}: account suspended. Needs a human decision.",
        }
    return {
        "found": True, "team": row["team"], "diagnosis": "active",
        "environment": row["environment"], "action": "troubleshoot_login", "needs_ticket": False,
        "summary": f"{row['team']}: registered and provisioned ({row['environment']}). Access looks fine.",
    }
