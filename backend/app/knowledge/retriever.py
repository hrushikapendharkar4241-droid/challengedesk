"""Keyword retrieval with TF-IDF + cosine similarity.

Why TF-IDF and not embeddings? It needs no model download, runs instantly,
and its scores are easy to explain (0 = no shared terms, 1 = identical).
Embeddings (e.g. ChromaDB) are a planned upgrade; the evaluation script makes
the two directly comparable.
"""
from __future__ import annotations

import threading
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ..config import settings
from .loader import Chunk, load_chunks


class Index:
    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks
        self.vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
        corpus = [f"{c.doc_title} {c.section} {c.section} {c.text}" for c in chunks]
        self.matrix = self.vectorizer.fit_transform(corpus)

    def search(self, query: str, top_k: int) -> list[dict[str, Any]]:
        if not self.chunks or not query.strip():
            return []
        scores = cosine_similarity(self.vectorizer.transform([query]), self.matrix)[0]
        ranked = scores.argsort()[::-1][:top_k]
        return [
            {
                "chunk_id": self.chunks[i].chunk_id,
                "doc_id": self.chunks[i].doc_id,
                "doc_title": self.chunks[i].doc_title,
                "section": self.chunks[i].section,
                "text": self.chunks[i].text,
                "score": round(float(scores[i]), 4),
            }
            for i in ranked if scores[i] > 0
        ]


_index: Index | None = None
_lock = threading.Lock()


def get_index() -> Index:
    global _index
    with _lock:
        if _index is None:
            _index = Index(load_chunks(settings.knowledge_dir))
        return _index


def rebuild_index() -> int:
    global _index
    with _lock:
        _index = Index(load_chunks(settings.knowledge_dir))
        return len(_index.chunks)


def search_knowledge(query: str, top_k: int | None = None) -> list[dict[str, Any]]:
    return get_index().search(query, top_k or settings.retrieval_top_k)


def get_chunk(chunk_id: str) -> Chunk | None:
    return next((c for c in get_index().chunks if c.chunk_id == chunk_id), None)
