"""LLM providers behind one tiny interface: `complete_json(system, user) -> dict | None`.

- offline            : no model at all. Always returns None, so every agent
                       uses its rule-based fallback. Lets the app run anywhere.
- ollama             : local model via Ollama (free, runs on your laptop)
- groq / gemini      : free-tier cloud APIs through their OpenAI-compatible endpoints
- openai_compatible  : any other OpenAI-style endpoint (set LLM_BASE_URL)

Agents never trust the output blindly: they validate it, and on any error
(timeout, bad JSON, wrong fields) they fall back to rules and log that.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import httpx

from ..config import settings

DEFAULTS = {
    "ollama": {"model": "llama3.2:3b"},
    "groq": {"model": "llama-3.3-70b-versatile", "base_url": "https://api.groq.com/openai/v1"},
    "gemini": {"model": "gemini-2.5-flash", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai"},
    "openai_compatible": {"model": "", "base_url": ""},
}


class LLMError(Exception):
    pass


@dataclass
class LLMResult:
    data: dict[str, Any]
    provider: str
    model: str
    latency_ms: int


def extract_json(text: str) -> dict[str, Any]:
    """Models sometimes wrap JSON in ```fences``` or add chatter; pull out the object."""
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise LLMError("no JSON object in model output")
        try:
            value = json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise LLMError(f"invalid JSON from model: {exc}") from exc
    if not isinstance(value, dict):
        raise LLMError("model output is not a JSON object")
    return value


class BaseLLM:
    name = "base"
    model = ""

    def complete_json(self, system: str, user: str) -> LLMResult | None:
        raise NotImplementedError


class OfflineLLM(BaseLLM):
    name = "offline"
    model = "rule-based-fallback"

    def complete_json(self, system: str, user: str) -> LLMResult | None:
        return None


class OllamaLLM(BaseLLM):
    name = "ollama"

    def __init__(self) -> None:
        self.model = settings.llm_model or DEFAULTS["ollama"]["model"]

    def complete_json(self, system: str, user: str) -> LLMResult | None:
        start = time.monotonic()
        try:
            r = httpx.post(
                f"{settings.ollama_url.rstrip('/')}/api/chat",
                json={
                    "model": self.model, "stream": False, "format": "json",
                    "options": {"temperature": 0},
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                },
                timeout=settings.llm_timeout_s,
            )
            r.raise_for_status()
            content = r.json()["message"]["content"]
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise LLMError(f"ollama call failed: {exc}") from exc
        return LLMResult(extract_json(content), self.name, self.model, int((time.monotonic() - start) * 1000))


class OpenAICompatibleLLM(BaseLLM):
    def __init__(self, provider: str) -> None:
        self.name = provider
        d = DEFAULTS[provider]
        self.model = settings.llm_model or d["model"]
        self.base_url = (settings.llm_base_url or d["base_url"]).rstrip("/")
        if not self.base_url or not self.model:
            raise LLMError(f"{provider}: set LLM_BASE_URL and LLM_MODEL")
        if not settings.llm_api_key:
            raise LLMError(f"{provider}: set LLM_API_KEY")

    def complete_json(self, system: str, user: str) -> LLMResult | None:
        start = time.monotonic()
        try:
            r = httpx.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                json={
                    "model": self.model, "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                },
                timeout=settings.llm_timeout_s,
            )
            r.raise_for_status()
            content = r.json()["choices"][0]["message"]["content"]
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise LLMError(f"{self.name} call failed: {exc}") from exc
        return LLMResult(extract_json(content), self.name, self.model, int((time.monotonic() - start) * 1000))


@lru_cache(maxsize=1)
def get_llm() -> BaseLLM:
    p = settings.llm_provider.lower()
    if p == "offline":
        return OfflineLLM()
    if p == "ollama":
        return OllamaLLM()
    if p in ("groq", "gemini", "openai_compatible"):
        return OpenAICompatibleLLM(p)
    raise ValueError(f"unknown LLM_PROVIDER {p!r}")
