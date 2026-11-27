"""Triage agent: category + urgency for every question.

AI first (if a provider is configured), rules as the fallback. The AI's
answer is only accepted if it's valid JSON with allowed values.
"""
from __future__ import annotations

import re
from typing import Any

from ..guardrails import wrap_untrusted
from ..llm.providers import LLMError, get_llm
from .spec import get_spec

CATEGORIES = ["access", "how_to", "bug", "rules", "feedback", "other"]
URGENCIES = ["high", "medium", "low"]

# Rule-based fallback: weighted keyword hits per category.
KEYWORDS: dict[str, list[tuple[str, int]]] = {
    "access": [(r"\blog ?in\b|\bsign ?in\b|\blogin\b", 2), (r"\baccess\b", 2), (r"\bprovision", 3),
               (r"\bwelcome email\b", 3), (r"\bnot provisioned\b", 3), (r"\bpending\b", 2),
               (r"\bconfirm(?:ation)? (?:link|email)\b", 2), (r"\bcan'?t (?:open|get into|enter)\b", 2),
               (r"\blocked out\b", 3), (r"\bsandbox\b", 1), (r"\bsso\b", 2)],
    "bug": [(r"\berror\b", 2), (r"\bfail(?:s|ed|ing|ure)?\b", 2), (r"\bcrash", 3), (r"\bbroken\b", 2),
            (r"\btime ?out\b", 2), (r"\bnot working\b", 2), (r"\bbug\b", 3), (r"\bexception\b", 2),
            (r"\b500\b", 2), (r"\bstuck\b", 1), (r"\bwrong (?:answers?|decisions?|output)\b", 2)],
    "rules": [(r"\bdeadline\b", 2), (r"\beligib", 3), (r"\bteam size\b|\bhow many (?:members|people)\b", 3),
              (r"\bjudg", 2), (r"\bcriteria\b", 2), (r"\brules?\b", 2), (r"\bdisqualif", 3),
              (r"\bclose[sd]?\b", 1), (r"\blate\b", 1), (r"\bprize\b", 2), (r"\bone entry\b|\bmore than one team\b", 3),
              (r"\bintellectual property\b|\bown(?:ership)?\b", 2), (r"\bfee\b|\bcost\b|\bfree\b", 2),
              (r"\bsubmi(?:t|ssion)\b", 1), (r"\bvideo\b", 1)],
    "how_to": [(r"\bhow (?:do|can|should) (?:i|we)\b|\bhow to\b", 2), (r"\bwhere (?:can|do) (?:i|we)\b", 2),
               (r"\bcreate\b|\bbuild\b|\bconnect\b|\badd\b", 1), (r"\bagent\b|\bprocess\b|\bworkflow\b", 1),
               (r"\bcan (?:i|we)\b", 1), (r"\bregister\b", 1)],
    "feedback": [(r"\bsuggest", 2), (r"\bfeedback\b", 3), (r"\blove\b|\bgreat\b|\bawesome\b|\bthank", 2),
                 (r"\bcomplain", 2), (r"\bwould be nice\b|\bplease add\b|\bwish\b", 2), (r"\bconfusing\b", 1)],
}
PRIORITY = ["access", "bug", "rules", "how_to", "feedback", "other"]
HIGH_URGENCY = re.compile(r"\burgent\b|\basap\b|\bblocked\b|\bcan'?t\b|\bcannot\b|\bunable\b|\btoday\b|\btomorrow\b|\bimmediately\b", re.I)


def rule_based_triage(subject: str, text: str) -> dict[str, Any]:
    blob = f"{subject}\n{text}"
    scores = {cat: sum(w for rx, w in pats if re.search(rx, blob, re.I)) for cat, pats in KEYWORDS.items()}
    best = max(scores.values())
    category = "other" if best == 0 else next(c for c in PRIORITY if scores.get(c) == best)
    if category in ("feedback", "other"):
        urgency = "low"
    elif category in ("access", "bug") and HIGH_URGENCY.search(blob):
        urgency = "high"
    else:
        urgency = "medium"
    return {"category": category, "urgency": urgency, "reason": f"keyword scores {scores}", "source": "rules"}


def _validate(data: dict[str, Any]) -> dict[str, Any] | None:
    cat, urg = str(data.get("category", "")).lower(), str(data.get("urgency", "")).lower()
    if cat not in CATEGORIES or urg not in URGENCIES:
        return None
    return {"category": cat, "urgency": urg, "reason": str(data.get("reason", ""))[:300]}


def triage(subject: str, masked_text: str) -> dict[str, Any]:
    spec = get_spec("triage_agent")
    system = spec.system_prompt() + (
        '\n\nRespond with ONLY a JSON object: {"category": one of '
        f"{CATEGORIES}, \"urgency\": one of {URGENCIES}, \"reason\": short explanation}}"
    )
    user = f"Subject: {subject}\n" + wrap_untrusted(masked_text)
    llm = get_llm()
    try:
        result = llm.complete_json(system, user)
    except LLMError as exc:
        out = rule_based_triage(subject, masked_text)
        out["fallback_reason"] = str(exc)[:200]
        return out
    if result is None:  # offline provider
        return rule_based_triage(subject, masked_text)
    valid = _validate(result.data)
    if valid is None:
        out = rule_based_triage(subject, masked_text)
        out["fallback_reason"] = "model output failed validation"
        return out
    valid.update({"source": "llm", "model": f"{result.provider}:{result.model}", "latency_ms": result.latency_ms})
    return valid
