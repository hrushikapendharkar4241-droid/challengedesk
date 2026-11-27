"""Splits the markdown knowledge base into passages ("chunks").

One chunk = one `## section` of a document. Small, self-contained chunks
make retrieval more precise and citations easy to check.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Chunk:
    chunk_id: str      # e.g. "registration#2"
    doc_id: str        # file name without .md
    doc_title: str     # the document's "# Title"
    section: str       # the "## Section" heading
    text: str          # section body


def _clean(text: str) -> str:
    # drop the disclaimer blockquote, collapse whitespace
    text = re.sub(r"^>.*$", "", text, flags=re.MULTILINE)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def load_chunks(knowledge_dir: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(Path(knowledge_dir).glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        doc_id = path.stem
        title_match = re.search(r"^# (.+)$", raw, flags=re.MULTILINE)
        doc_title = title_match.group(1).strip() if title_match else doc_id
        parts = re.split(r"^## (.+)$", raw, flags=re.MULTILINE)
        # parts = [preamble, heading1, body1, heading2, body2, ...]
        for i in range(1, len(parts), 2):
            heading, body = parts[i].strip(), _clean(parts[i + 1])
            if body:
                chunks.append(Chunk(f"{doc_id}#{(i + 1) // 2}", doc_id, doc_title, heading, body))
    return chunks
