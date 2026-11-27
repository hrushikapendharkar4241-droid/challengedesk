import pytest

from app import graph
from app.config import settings
from app.db import init_db
from app.llm import providers


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    """Every test gets its own empty database and the offline LLM."""
    monkeypatch.setattr(settings, "db_path", str(tmp_path / "test.db"))
    monkeypatch.setattr(settings, "llm_provider", "offline")
    providers.get_llm.cache_clear()
    graph._graph = None
    init_db()
    yield
    providers.get_llm.cache_clear()


class FakeLLM(providers.BaseLLM):
    """Returns whatever JSON you give it -- lets tests simulate a misbehaving model."""
    name = "fake"
    model = "fake-1"

    def __init__(self, responses):
        self.responses = list(responses)

    def complete_json(self, system, user):
        if not self.responses:
            return None
        nxt = self.responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return providers.LLMResult(nxt, self.name, self.model, 1)


@pytest.fixture
def fake_llm(monkeypatch):
    def install(*responses):
        fake = FakeLLM(responses)
        for mod in ("app.agents.triage", "app.agents.knowledge", "app.insights"):
            monkeypatch.setattr(f"{mod}.get_llm", lambda: fake)
        return fake
    return install
