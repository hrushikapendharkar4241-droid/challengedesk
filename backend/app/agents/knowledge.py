"""Knowledge agent: draft an answer grounded in retrieved passages.

Pipeline:
  1. retrieve passages (tool call, permission-checked)
  2. if best score < threshold -> "insufficient" (no AI call at all)
  3. ask the AI for {status, answer, citations[{chunk_id, quote}]}
     (offline: extractive fallback picks the best-matching sentence)
  4. verify citations in code; failure -> "insufficient"
"""
from __future__ import annotations

import re
from typing import Any

from ..config import settings
from ..guardrails import wrap_untrusted
from ..knowledge.citations import verify_citations
from ..llm.providers import LLMError, get_llm
from ..tools.registry import use_tool
from .spec import get_spec

_STOP = set("""a an the and or but if to of in on for with at by from is are was were be been am i we you my our your
it this that these those do does did can could should would how what when where why who which there their them me us
please hi hello thanks thank team""".split())


def _terms(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9']+", text.lower()) if w not in _STOP and len(w) > 2}


def _sentences(text: str) -> list[str]:
    flat = re.sub(r"\s+", " ", text)
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\"'])", flat) if len(s.strip()) > 25]


def extractive_draft(question: str, passages: list[dict[str, Any]]) -> dict[str, Any]:
    """Rule-based fallback: answer with the most relevant sentence(s) of the top passage."""
    top = passages[0]
    q = _terms(question)
    sents = _sentences(top["text"])
    if not sents:
        return {"status": "insufficient", "answer": "", "citations": []}
    ranked = sorted(sents, key=lambda s: len(q & _terms(s)), reverse=True)
    best = ranked[0]
    # add the next sentence if it shares terms too (gives a more complete answer)
    idx = sents.index(best)
    extra = sents[idx + 1] if idx + 1 < len(sents) and q & _terms(sents[idx + 1]) else ""
    answer = f"From the \"{top['doc_title']}\" guide ({top['section']}): {best}" + (f" {extra}" if extra else "")
    return {"status": "answer", "answer": answer, "citations": [{"chunk_id": top["chunk_id"], "quote": best}]}


def _llm_draft(question: str, passages: list[dict[str, Any]]) -> dict[str, Any] | None:
    spec = get_spec("knowledge_agent")
    system = spec.system_prompt() + (
        "\n\nUse ONLY the passages below. Respond with ONLY a JSON object:\n"
        '{"status": "answer" or "insufficient", "answer": "2-4 friendly sentences", '
        '"citations": [{"chunk_id": "...", "quote": "exact sentence copied word-for-word from that passage"}]}\n'
        'If the passages do not answer the question, use status "insufficient".'
    )
    ctx = "\n\n".join(f"[{p['chunk_id']}] {p['doc_title']} > {p['section']}\n{p['text']}" for p in passages)
    user = f"PASSAGES:\n{ctx}\n\nQUESTION:\n{wrap_untrusted(question)}"
    result = get_llm().complete_json(system, user)
    if result is None:
        return None
    d = result.data
    status = d.get("status")
    if status not in ("answer", "insufficient") or not isinstance(d.get("citations", []), list):
        raise LLMError("knowledge draft failed schema validation")
    return {
        "status": status, "answer": str(d.get("answer", ""))[:1500],
        "citations": [{"chunk_id": str(c.get("chunk_id", "")), "quote": str(c.get("quote", ""))}
                      for c in d.get("citations", []) if isinstance(c, dict)],
        "model": f"{result.provider}:{result.model}", "latency_ms": result.latency_ms,
    }


def answer_question(question_id: str | None, query: str, agent: str = "knowledge_agent") -> dict[str, Any]:
    passages = use_tool(agent, "search_knowledge", question_id, query=query)
    best = passages[0]["score"] if passages else 0.0
    out: dict[str, Any] = {"query": query, "passages": passages, "best_score": best,
                           "threshold": settings.retrieval_min_score}
    if best < settings.retrieval_min_score:
        out.update(status="insufficient", reason=f"best passage score {best} is below threshold {settings.retrieval_min_score}")
        return out

    source = "llm"
    try:
        draft = _llm_draft(query, passages)
    except LLMError as exc:
        draft, source = None, "rules"
        out["fallback_reason"] = str(exc)[:200]
    if draft is None:
        draft, source = extractive_draft(query, passages), "rules"
    out.update(draft)
    out["source"] = source

    if out["status"] == "insufficient":
        out["reason"] = "the agent said the passages do not answer the question"
        return out
    ok, problems = verify_citations(out.get("citations", []), passages)
    out["citation_check"] = {"ok": ok, "problems": problems}
    if not ok:
        out["status"] = "insufficient"
        out["reason"] = "citation verification failed: " + "; ".join(problems)
    return out
