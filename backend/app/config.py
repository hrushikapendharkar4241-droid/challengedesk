"""Central configuration, read from environment variables.

Everything has a safe default so the app runs with zero setup:
- LLM_PROVIDER=offline  -> no AI model needed (rule-based fallback, NOT an LLM)
- SQLite database file in ./data
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass
class Settings:
    # --- storage -------------------------------------------------------------
    db_path: str = field(default_factory=lambda: _env("DB_PATH", str(BACKEND_DIR / "data" / "challengedesk.db")))
    knowledge_dir: str = field(default_factory=lambda: _env("KNOWLEDGE_DIR", str(BACKEND_DIR / "knowledge_base")))
    agents_dir: str = field(default_factory=lambda: _env("AGENTS_DIR", str(BACKEND_DIR / "agents")))
    seed_file: str = field(default_factory=lambda: _env("SEED_FILE", str(BACKEND_DIR / "data" / "participants.json")))

    # --- LLM -----------------------------------------------------------------
    # offline | ollama | groq | gemini | openai_compatible
    llm_provider: str = field(default_factory=lambda: _env("LLM_PROVIDER", "offline"))
    llm_model: str = field(default_factory=lambda: _env("LLM_MODEL", ""))
    llm_api_key: str = field(default_factory=lambda: _env("LLM_API_KEY", ""))
    llm_base_url: str = field(default_factory=lambda: _env("LLM_BASE_URL", ""))
    ollama_url: str = field(default_factory=lambda: _env("OLLAMA_URL", "http://localhost:11434"))
    llm_timeout_s: float = field(default_factory=lambda: float(_env("LLM_TIMEOUT_S", "60")))

    # --- retrieval / guardrails ---------------------------------------------
    # Minimum cosine similarity of the best passage before we trust it.
    # Tune this with eval/run_eval.py: higher = fewer wrong answers, more escalations.
    retrieval_min_score: float = field(default_factory=lambda: float(_env("RETRIEVAL_MIN_SCORE", "0.12")))
    retrieval_top_k: int = field(default_factory=lambda: int(_env("RETRIEVAL_TOP_K", "4")))

    # --- auth (demo-level) ---------------------------------------------------
    support_token: str = field(default_factory=lambda: _env("SUPPORT_TOKEN", "support-demo-token"))

    # --- frontend ------------------------------------------------------------
    frontend_dist: str = field(default_factory=lambda: _env("FRONTEND_DIST", str(BACKEND_DIR.parent / "frontend" / "dist")))


settings = Settings()
