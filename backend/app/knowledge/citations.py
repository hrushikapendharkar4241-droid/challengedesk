"""Citation verification -- done in code, not trusted to the model.

After the AI drafts an answer, every citation is checked:
  1. the cited chunk_id must be one of the passages we actually retrieved
  2. the quote must appear word-for-word in that passage
  3. the quote must be long enough to mean something (>= MIN_QUOTE_CHARS)
If any check fails, the draft is rejected and the question is escalated.
This makes an invented citation impossible to pass through, not just unlikely.
"""
from __future__ import annotations

import re
from typing import Any

MIN_QUOTE_CHARS = 25

_TRANSLATE = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})


def normalize(text: str) -> str:
    text = text.translate(_TRANSLATE).lower()
    text = re.sub(r"[*_`]", "", text)          # ignore markdown emphasis
    text = re.sub(r"\s+", " ", text)
    return text.strip().strip(" .\"'")


def verify_citations(citations: list[dict[str, Any]], retrieved: list[dict[str, Any]]) -> tuple[bool, list[str]]:
    """Return (all_ok, problems)."""
    if not citations:
        return False, ["no citations given"]
    by_id = {r["chunk_id"]: r for r in retrieved}
    problems: list[str] = []
    for c in citations:
        cid, quote = c.get("chunk_id", ""), c.get("quote", "") or ""
        if cid not in by_id:
            problems.append(f"{cid or '(missing id)'} was not among the retrieved passages")
            continue
        nq = normalize(quote)
        if len(nq) < MIN_QUOTE_CHARS:
            problems.append(f"quote for {cid} is too short to verify")
        elif nq not in normalize(by_id[cid]["text"]):
            problems.append(f"quote for {cid} does not appear in the passage")
    return not problems, problems
