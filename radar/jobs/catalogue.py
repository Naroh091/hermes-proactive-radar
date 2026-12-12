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


_NAMED = re.compile(r"mcp__[a-z0-9_.-]{1,60}__[a-z0-9_.-]{1,60}", re.IGNORECASE)


def task_needed_tools(store: Any, task_id: str, catalogue: dict[str, list[str]] | None = None, *, limit: int = 6) -> list[str]:
    """The connector tools this task's steps needed: what was recorded as they ran, then the tools their results name
    as refused, for the steps that ran before anything was recorded («radar refused mcp__cloudflare_naroh__execute» in
    a job's own account of what stopped it). Only names a connector of the profile really has."""
    try:
        names = list(store.needed_tools_for_task(task_id, limit=limit))
    except Exception:
        names = []
    try:
        jobs = store.list_jobs(task_id=task_id, limit=12)
    except Exception:
        jobs = []
    found: list[str] = []
    for job in jobs:
        text = f"{job.get('error') or ''} {job.get('result_summary') or ''}"
        found.extend(match.group(0).lower().rstrip(".") for match in _NAMED.finditer(text))
    if found:
        catalogue = connector_tools() if catalogue is None else catalogue
        for name in found:
            if name not in names and known(name, catalogue):
                names.append(name)
    return names[:limit]


def task_text(store: Any, task: dict[str, Any], history: list[dict[str, Any]] | None = None) -> str:
    """What a task is about, in words: its title and summary, its steps and what their results said."""
    parts = [str(task.get("title") or ""), str(task.get("summary") or "")] + [str(p.get("title") or "") for p in (history or [])[:8]]
    try:
        parts += [f"{job.get('result_summary') or ''} {job.get('error') or ''}" for job in store.list_jobs(task_id=task["id"], limit=6)]
    except Exception:
        pass
    return " ".join(parts)
