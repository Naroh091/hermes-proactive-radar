"""The connector tools this profile has, read from the host's schema cache (no server is spawned).

Used to know, before the owner is asked to approve a step, which connector tool the step would need, so the approval
can name it. On 2026-12-11 the owner approved «recreate the DNS record» and the step failed for want of a tool that
nothing had named; they asked, rightly, why the first try should fail at all.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .firewall import GRANT_NAME, only_looks

_PART = re.compile(r"[^a-z0-9_]")
_GENERIC = frozenset({"mcp", "server", "api", "http", "local", "localhost", "tools", "tool", "docs", "test", "prod", "main", "default"})


def _part(value: Any) -> str:
    return _PART.sub("_", str(value or "").strip().lower())


def full_name(server: Any, tool: Any) -> str:
    """``mcp__<server>__<tool>`` as the host names a connector's tool."""
    return f"mcp__{_part(server)}__{_part(tool)}"


def connector_tools(home: Path | None = None) -> dict[str, list[str]]:
    """``{server label: [full tool names]}`` for every connector in the host's cache; empty when it cannot be read."""
    try:
        if home is None:
            from hermes_constants import get_hermes_home  # type: ignore[import-not-found]  # host package

            home = Path(get_hermes_home())
        from ..providers.discovery import load_schema_cache

        cache = load_schema_cache(Path(home))
    except Exception:
        return {}
    out: dict[str, list[str]] = {}
    for server, tools in cache.items():
        names = [name for name in (full_name(server, tool) for tool in tools) if GRANT_NAME.match(name)]
        if names:
            out[_part(server)] = names
    return out


def known(name: Any, catalogue: dict[str, list[str]] | None = None) -> bool:
    """Whether this full tool name is one a connector of the profile really has."""
    wanted = str(name or "").strip().lower()
    return any(wanted in names for names in (connector_tools() if catalogue is None else catalogue).values())


def changing_tools_for(text: Any, catalogue: dict[str, list[str]] | None = None, *, servers: int = 4, per_server: int = 12) -> dict[str, list[str]]:
    """The tools that change something, of the connectors a task's text names («Cloudflare», «Trello»): what the
    planner may list on an external step. A catalogue of two thousand tools does not fit a prompt; the ones of the
    services the task is about do."""
    words = set(re.findall(r"[a-z0-9]{4,}", str(text or "").lower()))
    out: dict[str, list[str]] = {}
    for server, names in sorted((connector_tools() if catalogue is None else catalogue).items()):
        tokens = {token for token in server.split("_") if len(token) >= 4 and token not in _GENERIC}
        if not tokens & words:
            continue
        changing = [name for name in names if not only_looks(name.rsplit("__", 1)[-1])]
        if changing:
            out[server] = changing[:per_server]
        if len(out) >= servers:
            break
    return out
