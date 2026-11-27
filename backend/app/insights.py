"""Support insights. Numbers are computed in code; the AI only writes prose.

Guardrail: if the AI summary contains a number that isn't in the metrics,
the summary is thrown away and the rule-based summary is used instead.
"""
from __future__ import annotations

import json
import re
import statistics
from collections import Counter
from datetime import datetime
from typing import Any

from .db import connect, row_to_dict
from .llm.providers import LLMError, get_llm

_STOP = set("""a an the and or but if to of in on for with at by from is are was were be been am i we you my our your it
this that these those do does did can could should would how what when where why who which there their them me us please
hi hello thanks thank team not get got any have has just also still able""".split())


def _secs(a: str, b: str) -> float:
    return (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds()


def compute_metrics() -> dict[str, Any]:
    with connect() as conn:
        qs = [row_to_dict(r) for r in conn.execute("SELECT * FROM questions")]
        tickets = [row_to_dict(r) for r in conn.execute("SELECT * FROM tickets")]
        edits = conn.execute("SELECT detail FROM events WHERE action='approved'").fetchall()
    total = len(qs)
    by_state = Counter(q["state"] for q in qs)
    by_category = Counter(q["category"] or "untriaged" for q in qs)
    by_outcome = Counter(q["outcome"] or "pending" for q in qs)
    approved = [json.loads(e["detail"]) for e in edits]
    response_times = [_secs(q["created_at"], q["first_response_at"]) for q in qs if q["first_response_at"]]

    escalated_reasons: Counter[str] = Counter()
    doc_gaps: list[str] = []
    for q in qs:
        d = q.get("draft") or {}
        for r in d.get("reasons", []):
            key = "low docs match" if "below threshold" in r else (
                "citation check failed" if "citation" in r else (
                    "prompt injection" if "prompt_injection" in r else (
                        "confidential request" if "confidential_request" in r else r[:60])))
            escalated_reasons[key] += 1
            if key == "low docs match":
                doc_gaps.append(q["masked_text"][:110] + ("…" if len(q["masked_text"]) > 110 else ""))

    words: Counter[str] = Counter()
    for q in qs:
        words.update(w for w in re.findall(r"[a-z]{4,}", f"{q['subject']} {q['masked_text']}".lower()) if w not in _STOP)

    drafted = sum(1 for q in qs if q.get("draft"))
    auto_answerable = sum(1 for q in qs if (q.get("draft") or {}).get("kind") in ("answer", "answer_with_ticket"))
    return {
        "total_questions": total,
        "by_state": dict(by_state),
        "by_category": dict(by_category),
        "by_outcome": dict(by_outcome),
        "drafts_with_grounded_answer": auto_answerable,
        "grounded_answer_rate": round(auto_answerable / drafted, 2) if drafted else 0.0,
        "approved_total": len(approved),
        "approved_without_edit": sum(1 for a in approved if not a.get("edited")),
        "awaiting_approval": by_state.get("awaiting_approval", 0),
        "open_tickets": sum(1 for t in tickets if t["status"] == "open"),
        "tickets_by_kind": dict(Counter(t["kind"] for t in tickets)),
        "median_first_response_s": round(statistics.median(response_times), 1) if response_times else None,
        "escalation_reasons": dict(escalated_reasons.most_common(6)),
        "documentation_gaps": doc_gaps[:10],
        "top_terms": [w for w, _ in words.most_common(10)],
    }


def _rule_summary(m: dict[str, Any]) -> str:
    if not m["total_questions"]:
        return "No questions yet today."
    top = max(m["by_category"].values())
    leaders = sorted(c for c, n in m["by_category"].items() if n == top)
    cat_text = (f"the most common category is '{leaders[0]}'" if len(leaders) == 1
                else "no single category stands out (" + ", ".join(leaders) + " are tied)")
    parts = [
        f"{m['total_questions']} questions so far; {cat_text}.",
        f"{m['drafts_with_grounded_answer']} drafts were answered from the docs with verified citations.",
        f"{m['awaiting_approval']} {'draft is' if m['awaiting_approval'] == 1 else 'drafts are'} waiting for review and "
        f"{m['open_tickets']} {'ticket is' if m['open_tickets'] == 1 else 'tickets are'} open.",
    ]
    if m["documentation_gaps"]:
        parts.append("Docs gaps (questions the docs could not answer): " + "; ".join(m["documentation_gaps"][:5]) + ".")
    return " ".join(parts)


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text))


def daily_digest() -> dict[str, Any]:
    m = compute_metrics()
    suggestions = [f"Add an FAQ entry answering: \"{s}\"" for s in m["documentation_gaps"][:5]]
    summary, source = _rule_summary(m), "rules"
    try:
        from .agents.spec import get_spec
        spec = get_spec("insights_agent")
        res = get_llm().complete_json(
            spec.system_prompt() + '\n\nRespond with ONLY a JSON object: {"summary": "3-5 sentences for the challenge team"}',
            "METRICS (the only numbers you may use):\n" + json.dumps(m),
        )
        if res is not None:
            candidate = str(res.data.get("summary", "")).strip()
            allowed = _numbers(json.dumps(m))
            if candidate and _numbers(candidate) <= allowed:
                summary, source = candidate, f"llm:{res.provider}:{res.model}"
            else:
                source = "rules (AI summary rejected: it used numbers not in the metrics)"
    except LLMError as exc:
        source = f"rules (AI unavailable: {str(exc)[:80]})"
    return {"metrics": m, "summary": summary, "summary_source": source, "faq_suggestions": suggestions}
