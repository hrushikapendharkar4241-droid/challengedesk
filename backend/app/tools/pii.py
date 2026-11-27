"""Deterministic PII masking. Runs BEFORE any text reaches an AI model.

Why rule-based and not AI? Masking must be predictable and testable. An LLM
might "forget" to mask something; a regex never forgets (but it can miss
patterns it doesn't know, e.g. personal names).
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Pattern:
    kind: str
    regex: re.Pattern[str]
    validator: object = None  # optional callable(str) -> bool


def _luhn_ok(raw: str) -> bool:
    digits = [int(c) for c in raw if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


# Order matters: longer / more specific patterns first.
PATTERNS: list[Pattern] = [
    Pattern("API_KEY", re.compile(r"\b(?:sk|pk|rk|ghp|gho|xox[bp])[-_][A-Za-z0-9_\-]{16,}\b")),
    Pattern("EMAIL", re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")),
    Pattern("CARD", re.compile(r"\b(?:\d[ -]?){13,19}\b"), _luhn_ok),
    Pattern("AADHAAR", re.compile(r"\b[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}\b")),
    Pattern("PAN", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    Pattern("PHONE", re.compile(r"(?<![\w])(?:\+?91[ -]?)?[6-9]\d{4}[ -]?\d{5}\b")),
    Pattern("PHONE", re.compile(r"(?<![\w])\+\d{1,3}[ -]?\(?\d{2,4}\)?[ -]?\d{3,4}[ -]?\d{3,4}\b")),
]


def mask_pii(text: str) -> tuple[str, list[dict[str, str]]]:
    """Return (masked_text, findings). Findings never contain the raw value."""
    findings: list[dict[str, str]] = []
    masked = text
    for p in PATTERNS:
        def _sub(m: re.Match[str]) -> str:
            value = m.group(0)
            if p.validator and not p.validator(value):  # type: ignore[operator]
                return value
            findings.append({"kind": p.kind})
            return f"[{p.kind}]"
        masked = p.regex.sub(_sub, masked)
    return masked, findings
