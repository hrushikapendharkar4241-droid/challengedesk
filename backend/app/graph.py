"""The agent pipeline, orchestrated with LangGraph.

                         +--> escalate ----------------------+
                         |                                   |
 triage --(route)--------+--> access --(route)--> knowledge -+--> finalize -> END
                         |                  \\--> escalate    |
                         +--> knowledge --(route)------------+
                         +--> feedback ----------------------+

The graph always ends at `awaiting_approval`. It has no path that posts a
reply or creates a ticket -- those happen only in workflow.approve(), after a
human decides. Human-in-the-loop is enforced by the structure, not a prompt.
"""
from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from . import guardrails
from .agents.escalation import FEEDBACK_REPLY, HOLDING_REPLY, REFUSAL_REPLY, ticket_proposal
from .agents.knowledge import answer_question
from .agents.triage import triage
from .db import connect, dumps
from .lifecycle import current_state, transition
from .tools.registry import use_tool


class PipelineState(TypedDict, total=False):
    question_id: str
    email: str
    subject: str
    text: str                 # PII-masked text only
    triage: dict[str, Any]
    flags: list[dict[str, str]]
    access: dict[str, Any]
    knowledge: dict[str, Any]
    draft: dict[str, Any]


# Query used for the docs search after an access diagnosis
ACCESS_QUERIES = {
    "not_registered": "how to register a team registration form",
    "registration_pending": "registration pending confirmation link",
    "needs_provisioning": "when build environment access is provisioned",
    "active": "login problems cannot log in",
}
ACCESS_PREFIX = {
    "not_registered": "We couldn't find a challenge registration for the email address you wrote from.",
    "registration_pending": "Your team's registration is still waiting for confirmation.",
    "needs_provisioning": ("Your team is registered, but build environment access hasn't been provisioned for you yet. "
                           "We've asked the team to check your provisioning."),
    "active": "Your registration and build environment access both look fine on our side.",
}


def _save(qid: str, **fields: Any) -> None:
    cols = ", ".join(f"{k}=?" for k in fields)
    with connect() as conn:
        conn.execute(f"UPDATE questions SET {cols} WHERE id=?",
                     [dumps(v) if isinstance(v, (dict, list)) else v for v in fields.values()] + [qid])


# ----------------------------------------------------------------- nodes
def triage_node(state: PipelineState) -> PipelineState:
    qid = state["question_id"]
    flags = guardrails.scan(f"{state['subject']}\n{state['text']}")
    t = triage(state["subject"], state["text"])
    _save(qid, triage=t, category=t["category"], urgency=t["urgency"], flags=flags)
    transition(qid, "triaged", "triage_agent", "classified",
               {"category": t["category"], "urgency": t["urgency"], "source": t["source"], "flags": flags,
                **({"fallback_reason": t["fallback_reason"]} if "fallback_reason" in t else {})})
    return {"triage": t, "flags": flags}


def route_after_triage(state: PipelineState) -> str:
    if state.get("flags"):
        return "escalate"
    cat = state["triage"]["category"]
    if cat == "access":
        return "access"
    if cat == "feedback":
        return "feedback"
    return "knowledge"


def access_node(state: PipelineState) -> PipelineState:
    qid = state["question_id"]
    result = use_tool("access_agent", "check_access", qid, participant_email=state["email"])
    _save(qid, access=result)
    transition(qid, "access_checked", "access_agent", "registry_lookup",
               {"diagnosis": result["diagnosis"], "action": result["action"]})
    return {"access": result}


def route_after_access(state: PipelineState) -> str:
    return "escalate" if state["access"]["diagnosis"] == "suspended" else "knowledge"


def knowledge_node(state: PipelineState) -> PipelineState:
    qid = state["question_id"]
    access = state.get("access")
    if access:
        query, agent = ACCESS_QUERIES[access["diagnosis"]], "access_agent"
    else:
        query, agent = f"{state['subject']}. {state['text']}", "knowledge_agent"
    k = answer_question(qid, query, agent=agent)
    _save(qid, retrieval={"query": k["query"], "best_score": k["best_score"], "threshold": k["threshold"],
                          "passages": [{x: p[x] for x in ("chunk_id", "doc_title", "section", "score", "text")}
                                       for p in k["passages"]]})
    transition(qid, "retrieved", agent, "searched_docs",
               {"best_score": k["best_score"], "status": k["status"], "source": k.get("source"),
                **({"reason": k["reason"]} if k.get("reason") else {})})
    return {"knowledge": k}


def route_after_knowledge(state: PipelineState) -> str:
    return "finalize" if state["knowledge"]["status"] == "answer" else "escalate"


def feedback_node(state: PipelineState) -> PipelineState:
    return {"draft": {"kind": "acknowledgement", "reply": FEEDBACK_REPLY, "citations": [], "ticket": None,
                      "reasons": ["feedback is acknowledged, not answered"], "generated_by": "escalation_agent"}}


def escalate_node(state: PipelineState) -> PipelineState:
    t, flags = state["triage"], state.get("flags") or []
    reasons: list[str] = []
    context: dict[str, Any] = {"category": t["category"]}
    if flags:
        reasons += [f"{f['type']} detected (matched: \"{f['match']}\")" for f in flags]
        kind, reply, ticket_kind = "refusal", REFUSAL_REPLY, "security"
    else:
        kind, reply = "escalation", HOLDING_REPLY
        ticket_kind = "bug" if t["category"] == "bug" else "support"
        if state.get("access", {}).get("diagnosis") == "suspended":
            reasons.append("account is suspended - needs a human decision")
            ticket_kind = "access"
        k = state.get("knowledge")
        if k:
            reasons.append(k.get("reason", "docs did not answer the question"))
            context["best_doc_score"] = k["best_score"]
    if state.get("access"):
        context["access_check"] = state["access"]["summary"]
    ticket = ticket_proposal(ticket_kind, state["subject"], state["text"], t["urgency"], reasons, context)
    return {"draft": {"kind": kind, "reply": reply, "citations": [], "ticket": ticket,
                      "reasons": reasons, "generated_by": "escalation_agent"}}


def finalize_node(state: PipelineState) -> PipelineState:
    qid = state["question_id"]
    draft = state.get("draft")
    if draft is None:  # answer path
        k, t, access = state["knowledge"], state["triage"], state.get("access")
        reply = k["answer"]
        ticket = None
        kind = "answer"
        if access:
            reply = f"{ACCESS_PREFIX[access['diagnosis']]} {reply}"
            if access["needs_ticket"]:
                kind = "answer_with_ticket"
                ticket = ticket_proposal("provisioning", state["subject"], state["text"], t["urgency"],
                                         ["registered team without environment access"],
                                         {"access_check": access["summary"]})
        elif t["category"] == "bug":
            kind = "answer_with_ticket"
            reply += " We've also opened a ticket so an engineer can confirm whether this is a platform issue."
            ticket = ticket_proposal("bug", state["subject"], state["text"], t["urgency"],
                                     ["bug reports are always checked by an engineer"],
                                     {"docs_suggestion": k["citations"][0]["chunk_id"]})
        draft = {"kind": kind, "reply": reply, "citations": k["citations"], "ticket": ticket,
                 "reasons": [], "generated_by": f"knowledge_agent ({k.get('source')})"}
    _save(qid, draft=draft, outcome=draft["kind"])
    transition(qid, "drafted", draft["generated_by"].split(" ")[0], "drafted_reply",
               {"kind": draft["kind"], "has_ticket": bool(draft.get("ticket"))})
    transition(qid, "awaiting_approval", "system", "queued_for_human")
    return {"draft": draft}


def build_graph():
    g = StateGraph(PipelineState)
    g.add_node("triage", triage_node)
    g.add_node("access", access_node)
    g.add_node("knowledge", knowledge_node)
    g.add_node("feedback", feedback_node)
    g.add_node("escalate", escalate_node)
    g.add_node("finalize", finalize_node)
    g.add_edge(START, "triage")
    g.add_conditional_edges("triage", route_after_triage,
                            {"escalate": "escalate", "access": "access", "feedback": "feedback", "knowledge": "knowledge"})
    g.add_conditional_edges("access", route_after_access, {"escalate": "escalate", "knowledge": "knowledge"})
    g.add_conditional_edges("knowledge", route_after_knowledge, {"finalize": "finalize", "escalate": "escalate"})
    g.add_edge("feedback", "finalize")
    g.add_edge("escalate", "finalize")
    g.add_edge("finalize", END)
    return g.compile()


_graph = None


def run_pipeline(state: PipelineState) -> PipelineState:
    global _graph
    if _graph is None:
        _graph = build_graph()
    assert current_state(state["question_id"]) == "masked"
    return _graph.invoke(state)
