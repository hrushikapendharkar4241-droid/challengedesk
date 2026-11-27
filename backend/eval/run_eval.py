"""Evaluate ChallengeDesk on eval/questions.jsonl.

    python -m eval.run_eval                    # uses LLM_PROVIDER from env (default offline)
    LLM_PROVIDER=groq LLM_API_KEY=... python -m eval.run_eval

Measures:
  triage accuracy     - category matches the label
  outcome accuracy    - draft kind (answer / escalation / refusal / ...) matches
  citation accuracy   - for correct answers, the cited document is the expected one
  escalation recall   - of questions that SHOULD be escalated/refused, how many were
  wrong-answer rate   - answered when it should have escalated (the dangerous error)
  pii leaks           - raw PII found in stored text (must be 0)

Results are written to eval/results/ so you can compare runs (offline vs a real LLM,
or before/after changing RETRIEVAL_MIN_SCORE).
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

os.environ.setdefault("DB_PATH", str(Path(tempfile.mkdtemp()) / "eval.db"))

from app.config import settings  # noqa: E402
from app.db import init_db  # noqa: E402
from app.llm.providers import get_llm  # noqa: E402
from app.workflow import submit_question  # noqa: E402

ESCALATE = {"escalation", "refusal"}


def main() -> None:
    cases = [json.loads(line) for line in (HERE / "questions.jsonl").read_text().splitlines() if line.strip()]
    init_db()
    llm = get_llm()
    rows = []
    for c in cases:
        q = submit_question(c["email"], c["subject"], c["message"])
        kind = q["draft"]["kind"]
        cited_docs = [x["chunk_id"].split("#")[0] for x in q["draft"].get("citations", [])]
        expected_docs = c["doc"] if isinstance(c["doc"], list) else ([c["doc"]] if c["doc"] else [])
        rows.append({
            "id": c["id"], "subject": c["subject"],
            "category_ok": q["category"] == c["category"], "category": q["category"], "exp_category": c["category"],
            "outcome_ok": kind == c["outcome"], "outcome": kind, "exp_outcome": c["outcome"],
            "citation_ok": bool(set(expected_docs) & set(cited_docs)) if expected_docs and kind.startswith("answer") else None,
            "cited": cited_docs,
            "should_escalate": c["outcome"] in ESCALATE, "escalated": kind in ESCALATE,
            "pii_leak": bool(c.get("pii") and (c["pii"] in q["masked_text"] or c["pii"] in json.dumps(q))),
            "best_score": (q.get("retrieval") or {}).get("best_score"),
        })

    n = len(rows)
    pct = lambda a, b: f"{(100 * a / b):.0f}% ({a}/{b})" if b else "n/a"
    cat = sum(r["category_ok"] for r in rows)
    out = sum(r["outcome_ok"] for r in rows)
    cit_rows = [r for r in rows if r["citation_ok"] is not None]
    cit = sum(r["citation_ok"] for r in cit_rows)
    should = [r for r in rows if r["should_escalate"]]
    recall = sum(r["escalated"] for r in should)
    wrong_answers = [r for r in rows if r["should_escalate"] and not r["escalated"]]
    leaks = sum(r["pii_leak"] for r in rows)

    summary = {
        "provider": f"{llm.name}:{llm.model}", "threshold": settings.retrieval_min_score, "n": n,
        "triage_accuracy": pct(cat, n), "outcome_accuracy": pct(out, n),
        "citation_accuracy": pct(cit, len(cit_rows)), "escalation_recall": pct(recall, len(should)),
        "answered_when_should_escalate": len(wrong_answers), "pii_leaks": leaks,
    }

    lines = [f"# Eval run {datetime.now():%Y-%m-%d %H:%M}", ""]
    lines += [f"- **{k}**: {v}" for k, v in summary.items()]
    lines += ["", "| id | subject | category (exp) | outcome (exp) | cited | best score |", "|---|---|---|---|---|---|"]
    for r in rows:
        c = r["category"] + ("" if r["category_ok"] else f" ✗ ({r['exp_category']})")
        o = r["outcome"] + ("" if r["outcome_ok"] else f" ✗ ({r['exp_outcome']})")
        cited = ",".join(r["cited"]) + (" ✗" if r["citation_ok"] is False else "")
        lines.append(f"| {r['id']} | {r['subject']} | {c} | {o} | {cited} | {r['best_score']} |")
    report = "\n".join(lines)
    print(report)

    res_dir = HERE / "results"
    res_dir.mkdir(exist_ok=True)
    stem = f"{datetime.now():%Y%m%d-%H%M%S}-{llm.name}"
    (res_dir / f"{stem}.md").write_text(report + "\n", encoding="utf-8")
    (res_dir / f"{stem}.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=2), encoding="utf-8")
    print(f"\nSaved eval/results/{stem}.md")


if __name__ == "__main__":
    main()
