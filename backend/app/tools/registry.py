"""Permission-enforced tool calls.

Agents never import tools directly. They call `use_tool(agent, tool, ...)`.
The registry checks the agent's YAML `allowed_tools`; if the tool isn't
listed, the call is refused AND logged. That's governance in code, not in
a prompt -- a jailbroken model still can't create a ticket.
"""
from __future__ import annotations

from typing import Any, Callable

from ..agents.spec import get_spec
from ..lifecycle import log_event


class ToolPermissionError(PermissionError):
    pass


_TOOLS: dict[str, Callable[..., Any]] = {}


def register(name: str, fn: Callable[..., Any]) -> None:
    _TOOLS[name] = fn


def use_tool(agent: str, tool: str, audit_qid: str | None = None, /, **kwargs: Any) -> Any:
    """Call `tool` as `agent`. `audit_qid` = which question to log the call against."""
    spec = get_spec(agent)
    if tool not in spec.allowed_tools:
        if audit_qid:
            log_event(audit_qid, agent, "tool_denied", {"tool": tool})
        raise ToolPermissionError(f"{agent} is not allowed to use {tool}")
    if tool not in _TOOLS:
        raise KeyError(f"tool {tool!r} is not registered")
    result = _TOOLS[tool](**kwargs)
    if audit_qid:
        log_event(audit_qid, agent, "tool_call", {"tool": tool})
    return result


def _register_defaults() -> None:
    from ..knowledge.retriever import search_knowledge
    from .access import check_access
    from .tickets import create_ticket
    from ..workflow_actions import post_reply
    from ..insights import compute_metrics

    register("search_knowledge", search_knowledge)
    register("check_access", check_access)
    register("create_ticket", create_ticket)
    register("post_reply", post_reply)
    register("read_metrics", compute_metrics)


def ensure_registered() -> None:
    if not _TOOLS:
        _register_defaults()
