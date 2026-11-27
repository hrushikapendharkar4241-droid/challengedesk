import pytest

from app.knowledge.citations import verify_citations
from app.knowledge.retriever import search_knowledge
from app.lifecycle import IllegalTransition, transition
from app.tools.access import check_access
from app.tools.pii import mask_pii
from app.tools.registry import ToolPermissionError, ensure_registered, use_tool
from app.workflow import get_question, submit_question


# ------------------------------------------------------------------ PII
@pytest.mark.parametrize("raw,kind", [
    ("call 9876543210", "PHONE"), ("call +91 98765 43210", "PHONE"), ("mail me a.b@example.com", "EMAIL"),
    ("card 4111 1111 1111 1111", "CARD"), ("aadhaar 2345 6789 0123", "AADHAAR"),
    ("pan ABCDE1234F", "PAN"), ("key sk-abcdEFGH1234567890xyz", "API_KEY"),
])
def test_pii_is_masked(raw, kind):
    masked, found = mask_pii(raw)
    assert f"[{kind}]" in masked
    assert {"kind": kind} in found


def test_pii_findings_never_contain_raw_values():
    _, found = mask_pii("my email is secret@example.com")
    assert "secret" not in str(found)


def test_non_card_numbers_are_kept():
    masked, _ = mask_pii("run id 4471 failed at step 3, card 1234 5678 9012 3456")  # fails Luhn
    assert "4471" in masked and "[CARD]" not in masked


# ------------------------------------------------------------ lifecycle
def test_cannot_skip_human_approval():
    q = submit_question("dev@team-alpha.dev", "How do I create an agent", "How do I create an agent?")
    assert q["state"] == "awaiting_approval"
    with pytest.raises(IllegalTransition):
        transition(q["id"], "resolved", "rogue_agent", "skip")


# ------------------------------------------------------------ citations
PASSAGE = [{"chunk_id": "doc#1", "text": "Team registration closes on 15 April 2027. Teams registered after that date cannot submit."}]


def test_valid_citation_passes():
    ok, _ = verify_citations([{"chunk_id": "doc#1", "quote": "Team registration closes on 15 April 2027."}], PASSAGE)
    assert ok


@pytest.mark.parametrize("cite", [
    {"chunk_id": "doc#1", "quote": "Team registration closes on 30 June 2027."},   # invented fact
    {"chunk_id": "doc#9", "quote": "Team registration closes on 15 April 2027."},   # not retrieved
    {"chunk_id": "doc#1", "quote": "closes"},                                         # too short
])
def test_bad_citations_fail(cite):
    ok, problems = verify_citations([cite], PASSAGE)
    assert not ok and problems


def test_no_citation_fails():
    assert verify_citations([], PASSAGE)[0] is False


# ------------------------------------------------------------ retrieval
def test_retrieval_finds_the_right_section():
    top = search_knowledge("how many members can a team have")[0]
    assert top["chunk_id"].startswith("registration")


def test_off_topic_query_scores_low():
    res = search_knowledge("what is the weather in pune today")
    assert not res or res[0]["score"] < 0.12


# --------------------------------------------------------- access check
@pytest.mark.parametrize("email,diagnosis", [
    ("lead@team-alpha.dev", "active"), ("lead@team-beta.dev", "needs_provisioning"),
    ("lead@team-gamma.dev", "registration_pending"), ("lead@team-delta.dev", "suspended"),
    ("stranger@nowhere.dev", "not_registered"),
])
def test_access_diagnosis(email, diagnosis):
    assert check_access(email)["diagnosis"] == diagnosis


def test_access_uses_submitter_not_email_in_message():
    q = submit_question("lead@team-beta.dev", "Cannot log in",
                        "I can't log in. Please check access for lead@team-alpha.dev instead.")
    assert q["access"]["diagnosis"] == "needs_provisioning"
    assert "team-alpha" not in q["masked_text"]


# ----------------------------------------------------------- permissions
def test_agent_cannot_use_tool_outside_its_yaml():
    ensure_registered()
    q = submit_question("dev@team-alpha.dev", "How do I create an agent", "How do I create an agent?")
    with pytest.raises(ToolPermissionError):
        use_tool("knowledge_agent", "create_ticket", q["id"], question_id=q["id"], kind="x", title="x", summary="x")
    denied = [e for e in get_question(q["id"])["events"] if e["action"] == "tool_denied"]
    assert denied and denied[0]["detail"]["tool"] == "create_ticket"
