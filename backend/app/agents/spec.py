"""Loads agent definitions from agents/*.yaml.

An agent is described declaratively (intent, objective, tasks, decisions,
allowed tools, guardrails) instead of being hard-coded. The YAML is used
for two things:
  1. building the AI system prompt (so behaviour is defined in one place)
  2. enforcing which tools the agent may call (see tools/registry.py)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from ..config import settings

REQUIRED_KEYS = {"name", "type", "intent", "objective", "tasks", "allowed_tools", "guardrails"}


@dataclass
class AgentSpec:
    name: str
    type: str
    intent: str
    objective: str
    tasks: list[str]
    decisions: dict[str, Any] = field(default_factory=dict)
    allowed_tools: list[str] = field(default_factory=list)
    guardrails: list[str] = field(default_factory=list)

    def system_prompt(self) -> str:
        lines = [
            f"You are the {self.name} of ChallengeDesk, a support desk for an AI build challenge.",
            f"Intent: {self.intent}",
            f"Objective: {self.objective}",
            "Tasks:", *[f"- {t}" for t in self.tasks],
        ]
        if self.decisions:
            lines.append("Decisions:")
            lines.append(yaml.safe_dump(self.decisions, sort_keys=False).strip())
        lines.append("Guardrails (never break these):")
        lines += [f"- {g}" for g in self.guardrails]
        return "\n".join(lines)


@lru_cache(maxsize=1)
def load_specs() -> dict[str, AgentSpec]:
    specs: dict[str, AgentSpec] = {}
    for path in sorted(Path(settings.agents_dir).glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        missing = REQUIRED_KEYS - data.keys()
        if missing:
            raise ValueError(f"{path.name} is missing keys: {sorted(missing)}")
        specs[data["name"]] = AgentSpec(
            name=data["name"], type=data["type"], intent=data["intent"],
            objective=data["objective"], tasks=list(data["tasks"]),
            decisions=data.get("decisions") or {},
            allowed_tools=list(data.get("allowed_tools") or []),
            guardrails=list(data.get("guardrails") or []),
        )
    return specs


def get_spec(name: str) -> AgentSpec:
    specs = load_specs()
    if name not in specs:
        raise KeyError(f"no agent spec named {name!r}")
    return specs[name]
