from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import load_config
from .identity import ENTRY, PLUGIN_ID
from .llm import GRANT_COMMAND
from .scheduler import Scheduler, sync_configured_sources

log = logging.getLogger(__name__)


def _hermes_home() -> Path:
    try:
        from hermes_constants import get_hermes_home

        return Path(get_hermes_home())
    except ImportError:
        return Path(os.environ.get("HERMES_HOME") or (Path.home() / ".hermes"))


def setup_cli(parser: argparse.ArgumentParser) -> None:
    actions = parser.add_subparsers(dest="radar_action")
    actions.add_parser("status", help="Show scoped configuration and storage status")
    actions.add_parser("validate", help="Validate configuration without opening the database")
    actions.add_parser("run-once", help="Synchronize configured sources and run one scheduler cycle")
    actions.add_parser("discover", help="Classify the profile's MCP servers by the tools they expose")
    setup = actions.add_parser("setup", help="Interactive onboarding: trust level, owner, sources, Gmail push")
    setup.add_argument("--yes", action="store_true", help="Accept defaults without prompting")
    actions.add_parser("fallback", help="Whether radar may retry with Hermes' fallback_providers when the main model fails (status; Hermes grants it)")
    sync = actions.add_parser("sync", help="Sync one configured source now")
    sync.add_argument("source_id")
    replay = actions.add_parser("replay", help="Re-queue one signal; the gateway judges it again on its next tick")
    replay.add_argument("signal_id")
    tasks = actions.add_parser("tasks", help="List tracked tasks")
    tasks.add_argument("--all", action="store_true")
    task = actions.add_parser("task", help="Act on one task as the owner would from a notice: done, later, wait (--until), mute, unmute, reopen")
    task.add_argument("task_id")
    task.add_argument("task_action", choices=["done", "later", "wait", "mute", "unmute", "reopen"])
    task.add_argument("--until", default=None, help="For wait: ISO 8601 moment to wake the task up")
    explain = actions.add_parser("explain", help="Explain one task; --html writes a standalone report")
    explain.add_argument("task_id")
    explain.add_argument("--html", action="store_true")
    gmail = actions.add_parser("gmail", help="Gmail push helpers")
    gmail_sub = gmail.add_subparsers(dest="gmail_action")
    receiver = gmail_sub.add_parser("receiver", help="Run the push receiver standalone (foreground)")
    github = actions.add_parser("github", help="GitHub source helpers")
    github_sub = github.add_subparsers(dest="github_action")
    github_route = github_sub.add_parser("route", help="Install a radar-owned host webhook route for GitHub deliveries (no agent turn)")
    github_route.add_argument("name", nargs="?", default="github-radar")
    receiver.add_argument("--port", type=int)
    imp = actions.add_parser("import", help="Import data from another plugin")
    imp.add_argument("what", choices=["mail-intelligence"])
    imp.add_argument("--path", help="state.sqlite to import from")
    actions.add_parser("signals", help="Show recent signals and their triage")
    conn = actions.add_parser("connector", help="Command-line connectors (gws, the Hermes google-workspace script, any tool by mapping): test <source_id> | derive <command>")
    conn_sub = conn.add_subparsers(dest="connector_action")
    conn_test = conn_sub.add_parser("test", help="Run the conformance test of one configured source (search and read mail, or list events)")
    conn_test.add_argument("source_id")
    conn_derive = conn_sub.add_parser("derive", help="Work out with the model how a mail command maps onto Radar's operations, and test it")
    conn_derive.add_argument("command", help="The command to map, e.g. gog")
    conn_derive.add_argument("--source-id", default="", help="With --save: the id of the gmail source to write")
    conn_derive.add_argument("--address", default="", help="With --save: the mailbox address")
    conn_derive.add_argument("--save", action="store_true", help="Write the source into the plugin settings when the test passes")
    sim = actions.add_parser("simulate", help="Run a scenario (mails, events, chat turns from a YAML/JSON file) through the real pipeline against a scratch copy of the store, with the real model, and print what Radar would judge and say; nothing is sent")
    sim.add_argument("scenario", nargs="+", help="Scenario file(s); several run side by side, one host start-up for all")
    sim.add_argument("--fresh", action="store_true", help="Start from an empty store instead of a copy of the live one (no facts, habits or preferences)")
    sim.add_argument("--now", default="", help="Pretend it is this moment (ISO 8601); default: now")
    sim.add_argument("--json", action="store_true", help="Print the full report as JSON instead of the readable summary")
    warm = actions.add_parser("warmup", help="Learn the owner's habits from the last months of mail and calendar (runs inside the gateway): request it, or --status")
    warm.add_argument("--status", action="store_true", help="Show when the last pass ran and what it found")
    nxt = actions.add_parser("next", help="Launch the next notice now, ignoring quiet hours")
    nxt.add_argument("--dry-run", action="store_true", help="Only preview the next notice without sending it")


def _print(value: Any) -> None:
    print(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False, default=str))


def _connect_cli_mcp_sources(cfg: dict[str, Any]) -> None:
    """The CLI has its own process, so it must start its native MCP clients before a source sync.

    Gateway sources already use the host's connected clients. This only registers servers
    referenced by enabled sources; ctx.call_mcp still enforces the plugin's MCP allowlist.
    """
    names = {str(source["server"]) for source in cfg.get("sources") or []
             if source.get("enabled", True) and source.get("server")
             and source.get("provider") in {"generic_mcp", "gmail_mcp", "gcal_mcp"}}
    if not names:
        return
    try:
        from hermes_cli.config import load_config as load_host_config
        from tools.mcp.manager import register_mcp_servers
    except ImportError:
        log.debug("Hermes native MCP discovery is unavailable; using existing host connections")
        return
    configured = load_host_config().get("mcp_servers") or {}
    missing = names.difference(configured)
    if missing:
        log.warning("MCP servers missing from native discovery: %s", ", ".join(sorted(missing)))
    if names.difference(missing):
        register_mcp_servers({name: configured[name] for name in names.difference(missing)})


def command(ctx, args: argparse.Namespace) -> int:
    action = getattr(args, "radar_action", None)
    if not action:
        print("Usage: hermes radar {status|validate|run-once|discover|setup|fallback|sync|replay|tasks|task|explain|gmail|import|signals|next}")
        return 2
    try:
        if action == "discover":
            return _discover()
        if action == "setup":
            return _setup(ctx, yes=bool(getattr(args, "yes", False)))
        if action == "fallback":
            return _fallback()
        cfg = load_config(ctx)
        if action == "validate":
            _print({"valid": True, "enabled": cfg["enabled"], "mode": cfg["mode"], "trust": cfg["trust"]["level"], "sources": [s["id"] for s in cfg["sources"]]})
            return 0
        if action == "connector":
            if getattr(args, "connector_action", None) == "test":
                _connect_cli_mcp_sources(cfg)
            return _connector(ctx, cfg, args)
        if action == "simulate":
            from .simulate import run_files

            reports = asyncio.run(run_files(ctx, cfg, list(args.scenario), fresh=bool(args.fresh), now_text=args.now, hermes_home=str(_hermes_home())))
            if args.json:
                _print(reports[0] if len(reports) == 1 else reports)
            else:
                print("\n\n".join(report["summary"] for report in reports))
            failed = [report["name"] for report in reports if (report.get("expectations") or {}).get("failed")]
            if failed:
                print(f"\nExpectations not met in: {', '.join(failed)}", file=sys.stderr)
            return 1 if failed else 0
        if not cfg["enabled"]:
            if action == "status":
                _print({"enabled": False, "configured": False, "mode": cfg["mode"], "store": None})
                return 0
            _print({"error": "plugin_disabled", "hint": f"set {ENTRY}.settings.enabled: true"})
            return 1
        from . import _runtime, _store

        store = _store(ctx)
        if action == "status":
            _print({"store": store.status(), "pending_signals": store.pending_signal_count(),
                    "sources": [{"id": s["id"], "kind": s["kind"], "health": s.get("health"), "cursor": s.get("cursor")} for s in store.list_sources(enabled_only=False)]})
            return 0
        if action == "run-once":
            _connect_cli_mcp_sources(cfg)
            synced = sync_configured_sources(store, cfg)
            runtime = _runtime(ctx)
            runtime.reload_sources()
            result = asyncio.run(runtime.scheduler.tick())
            _print({"synced": synced, "cycle": result})
            return 0
        if action == "sync":
            _connect_cli_mcp_sources(cfg)
            sync_configured_sources(store, cfg)
            runtime = _runtime(ctx)
            runtime.reload_sources()
            adapter = runtime.sources.get(args.source_id) or runtime.sources.get(f"configured:{args.source_id}")
            if adapter is None:
                _print({"error": "unknown_source", "available": sorted(runtime.sources)})
                return 1
            adapter.push_requested = True
            result = asyncio.run(runtime.sync_source(adapter, datetime.now(timezone.utc)))
            _print({"added": result.added, "seen": result.seen, "ignored": result.ignored, "error": result.error, "cursor": result.cursor})
            return 0 if not result.error else 1
        if action == "replay":
            # Re-queued for the gateway, not processed here: the gateway has the mail providers (to read a lost
            # body again), the memory provider and the audit; and processing in this process with a lease that
            # expired at once raced the gateway into judging the same signal twice (2026-11-03).
            now = datetime.now(timezone.utc)
            signal = store.get_signal(args.signal_id)
            with store.transaction() as db:
                db.execute(
                    "UPDATE signals SET triage_status='pending', next_attempt_at=?, lease_until=NULL, attempts=0 WHERE profile_key=? AND owner_id=? AND id=?",
                    (now.isoformat().replace("+00:00", "Z"), *store._scope_values, signal["id"]),
                )
            _print({"queued": signal["id"], "group": signal.get("group_key"), "title": signal.get("title"), "note": "the gateway processes it on its next tick"})
            return 0
        if action == "tasks":
            statuses = None if getattr(args, "all", False) else ("open", "waiting", "needs_user", "in_progress", "snoozed")
            rows = []
            for task in store.list_tasks(statuses=statuses, limit=100):
                proposals = store.list_proposals(statuses=("pending", "sent", "snoozed", "waiting", "executing"), task_id=task["id"], limit=10)
                rows.append({"id": task["id"], "kind": task["kind"], "status": task["status"], "title": task["title"],
                             "due_at": task.get("due_at"), "next_review_at": task.get("next_review_at"),
                             "missing": [c.get("item") for c in task.get("checklist") or [] if isinstance(c, dict) and c.get("status") == "missing"],
                             "proposals": [{"id": p["id"], "title": p["title"], "status": p["status"], "class": p["action_class"]} for p in proposals]})
            _print(rows)
            return 0
        if action == "task":
            from .delivery.responses import act_on_task

            full_id = next((t["id"] for t in store.list_tasks(limit=500) if t["id"] == args.task_id or t["id"].startswith(args.task_id)), None)
            if full_id is None:
                _print({"error": "unknown_task"})
                return 1
            _print(act_on_task(store, cfg, task_id=full_id, action=args.task_action, actor="cli", now_dt=datetime.now(timezone.utc),
                               until=getattr(args, "until", None)))
            return 0
        if action == "explain":
            from . import explain_tool

            print(explain_tool(ctx, {"task_id": args.task_id, "html": bool(getattr(args, "html", False))}))
            return 0
        if action == "signals":
            _print([{k: v for k, v in s.items() if k not in {"raw_content", "meta", "extract"}} for s in store.list_signals(limit=30)])
            return 0
        if action == "warmup":
            from .i18n import t
            from .warmup import describe, last_run, request

            language = cfg.get("owner", {}).get("language", "es")
            if getattr(args, "status", False):
                print(describe(last_run(store), language))
                return 0
            request(store, datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), by="cli")
            print(t(language, "warmup_requested"))
            return 0
        if action == "next":
            from .delivery.preview import deliver_next, preview_next

            now_dt = datetime.now(timezone.utc)
            if getattr(args, "dry_run", False):
                _print(preview_next(store, cfg, now_dt))
            else:
                _print(deliver_next(store, cfg, now_dt))
            return 0
        if action == "github":
            if getattr(args, "github_action", None) == "route":
                _install_github_route(_hermes_home(), args.name)
                return 0
            print("Usage: hermes radar github route [name]")
            return 1
        if action == "gmail":
            return _gmail(ctx, cfg, args)
        if action == "import":
            return _import(ctx, cfg, args)
        print(f"Unknown radar action: {action}")
        return 2
    except Exception as exc:
        _print({"error": str(exc)})
        return 1


def _connector(ctx, cfg: dict[str, Any], args: argparse.Namespace) -> int:
    """``hermes radar connector test <source>`` and ``derive <command>``: command-line connectors are the ones the
    CLI can exercise itself (no MCP client here)."""
    import shlex

    from .connectors import derive_mapping, check_source

    home = str(_hermes_home())
    sub = getattr(args, "connector_action", None)
    if sub == "test":
        source = next((s for s in cfg["sources"] if s.get("id") == args.source_id), None)
        if source is None:
            _print({"error": "unknown_source", "available": [s["id"] for s in cfg["sources"]]})
            return 1
        result = check_source(source, hermes_home=home)
        _print(result)
        return 0 if result.get("ok") else 1
    if sub == "derive":
        from . import _runtime

        gate = _runtime(ctx).gate
        if not getattr(gate, "available", False):
            _print({"error": "no_model", "hint": "the model works out the mapping from the tool's help; none is available here"})
            return 1
        try:
            derived = asyncio.run(derive_mapping(gate, args.command))
        except Exception as exc:
            _print({"error": "mapping_not_derived", "detail": str(exc)[:300]})
            return 1
        source = {"id": args.source_id or f"cli-{shlex.split(args.command)[0]}", "kind": "gmail", "address": args.address, "provider": "cli", "server": "",
                  "labels": ["INBOX"], "interval_seconds": 300, "enabled": True, "mapping": derived["mapping"],
                  "push": {"enabled": False, "topic": ""}}
        checks = check_source(source, hermes_home=home)
        _print({"source": source, "notes": derived["notes"], "help_read": derived["help_commands"], "test": checks})
        if args.save and checks.get("ok") and "@" in args.address:
            sources = [s for s in cfg["sources"] if s.get("id") != source["id"]] + [source]
            setter = getattr(ctx, "set_config", None)
            if callable(setter):
                setter("sources", sources)
                print(f"Saved into {ENTRY}.settings.sources; restart the gateway to watch it.")
            else:
                print(f"No host config access here: add the source above to {ENTRY}.settings.sources by hand.")
        elif args.save:
            print("Not saved: the test failed or --address is missing.")
        return 0 if checks.get("ok") else 1
    print("Usage: hermes radar connector test <source_id> | derive <command> [--source-id ID --address ADDR --save]")
    return 2


# -- discovery and setup --------------------------------------------------------------------------
def _discover() -> int:
    from .providers.discovery import discover

    rows = discover(_hermes_home())
    for row in rows:
        mark = row["provider"] or ("unknown" if row["cached"] else "not cached")
        print(f"{row['server']:<28} {row['kind'] or '-':<10} {mark:<12} {row['package']}")
    if not rows:
        print("No mcp_servers configured in this profile.")
    return 0


def _ask(prompt: str, default: str = "", *, yes: bool = False) -> str:
    if yes:
        return default
    try:
        answer = input(f"{prompt}" + (f" [{default}]" if default else "") + ": ").strip()
    except EOFError:
        return default
    return answer or default


def _setup(ctx, *, yes: bool) -> int:
    from .providers.discovery import discover, suggest_sources
    from .trust import describe

    home = _hermes_home()
    cfg = load_config(ctx)
    from .trust import guide_text, level_summary
    from .i18n import language_of

    print("Radar setup\n")
    language = _ask("Language / 언어 (es | en | ko)", cfg["owner"].get("language") or "es", yes=yes)
    if language.strip() == "한국어":
        language = "ko"
    ko = language_of(language) == "ko"
    print("\n" + guide_text(language) + "\n")
    level = _ask("작업 권한 (cautious | balanced | autonomous)" if ko else "Trust level (cautious | balanced | autonomous)", cfg["trust"]["level"], yes=yes)
    if level not in ("cautious", "balanced", "autonomous"):
        level = "balanced"
    print(f"  {level_summary(level, language)}")
    if ko:
        print("  자동으로 진행하는 작업 유형은 " + ", ".join(describe(level)["auto_classes"]) + "입니다.")
    else:
        print(f"  ({', '.join(describe(level)['auto_classes'])} run alone; external asks)")
    _fallback_note(ko=ko)
    learn = _ask("처음 실행할 때 지난 12개월의 메일과 일정에서 반복되는 패턴을 찾을까요? (y/n)" if ko else "Learn your habits from the last 12 months of mail and calendar on the first start? (y/n)",
                 "y" if (cfg.get("warmup") or {}).get("enabled", True) else "n", yes=yes)
    owner_id = _ask("본인 식별자 (계속 사용할 이름)" if ko else "Owner id (any stable label)", cfg["owner"].get("id") or "owner", yes=yes)
    timezone_name = _ask("시간대 (한국은 Asia/Seoul)" if ko else "Timezone", cfg["owner"].get("timezone") or "UTC", yes=yes)
    quiet_start = _ask("방해 금지 시작 (HH:MM)" if ko else "Quiet hours start (HH:MM)", cfg["notifications"]["quiet_start"], yes=yes)
    quiet_end = _ask("방해 금지 종료 (HH:MM)" if ko else "Quiet hours end (HH:MM)", cfg["notifications"]["quiet_end"], yes=yes)
    brief_default = (cfg.get("brief") or {})
    brief_on = _ask("일정, 겹치는 약속, 필요한 답장을 정해진 시각에 알려드릴까요? (y/n)" if ko else "Morning brief with agenda, conflicts and replies owed at a fixed hour? (y/n)",
                    "y" if brief_default.get("enabled") else "n", yes=yes)
    brief_time = _ask("  브리핑 시각 (HH:MM)" if ko else "  brief time (HH:MM)", str(brief_default.get("time") or "07:00"), yes=yes) if brief_on.lower() == "y" else str(brief_default.get("time") or "07:00")
    platform = (_ask("알림을 받을 서비스 (연결된 telegram, discord, slack, whatsapp 등)" if ko else "Where should Radar write to you? A platform your gateway is connected to (telegram, discord, slack, whatsapp…)",
                     str(cfg["destination"].get("platform") or "telegram"), yes=yes) or "telegram").strip().lower()
    chat_id = _ask(f"{platform} 알림 대화방 ID (비워 두면 건너뜀)" if ko else f"{platform} chat id for notices (empty to skip)", str((cfg["destination"].get("address") or {}).get("chat_id") or ""), yes=yes)
    owner_platform_id = _ask(f"{platform} 본인 사용자 ID" if ko else f"{platform} user id of the owner", str(cfg["destination"].get("owner_platform_id") or ""), yes=yes) if chat_id else ""

    rows = discover(home)
    existing = {s["id"]: s for s in cfg["sources"]}
    chosen: list[dict[str, Any]] = [s for s in cfg["sources"] if s.get("kind") == "http_status"]
    mcp_servers: list[str] = []
    print("\nMCP 서버와 명령줄 연결 도구" if ko else "\nMCP servers and command-line connectors:")
    for row in rows:
        name = row.get("server") or row.get("label") or row.get("provider") or "?"
        unknown = ("알 수 없음" if row["cached"] else "미확인") if ko else ("unknown" if row["cached"] else "not cached")
        state = row["provider"] or unknown
        if row.get("cli"):
            if ko:
                state += " (준비됨)" if row.get("ready") else " (연결 설정 또는 인증 필요)"
            else:
                state += " (ready)" if row.get("ready") else " (not ready: derive its mapping or authorise it first)"
        print(f"  {name:<44} {row['kind'] or '-':<10} {state}")
    for suggestion in suggest_sources(rows):
        current = existing.get(suggestion["id"], {})
        merged = {**suggestion, **{k: v for k, v in current.items() if k in suggestion}}
        via = suggestion.get("server") or f"{suggestion['provider']} (command-line)"
        if suggestion["kind"] == "gmail":
            use = _ask(f"Gmail을 확인할까요? ({via}) (y/n)" if ko else f"Watch Gmail through {via}? (y/n)", "y" if current or yes else "n", yes=yes)
            if use.lower() != "y":
                continue
            merged["address"] = _ask(f"  {via}에 연결한 메일 주소" if ko else f"  email address of {via}", current.get("address", ""), yes=yes)
            if "@" not in merged["address"]:
                print("  메일 주소가 없어 건너뛰었습니다." if ko else "  skipped: an address is required")
                continue
            push = dict(current.get("push") or merged.get("push") or {})
            if not suggestion.get("server"):
                push["enabled"] = False  # a command-line connector polls
                merged["push"] = push
                chosen.append(merged)
                continue
            want_push = _ask("  Gmail 푸시(Pub/Sub)를 사용할까요? (y/n)" if ko else "  enable Gmail push (Pub/Sub)? (y/n)", "y" if push.get("enabled") else "n", yes=yes)
            if want_push.lower() == "y":
                push["enabled"] = True
                push["topic"] = _ask("  Pub/Sub 주제 (projects/<id>/topics/<name>)" if ko else "  Pub/Sub topic (projects/<id>/topics/<name>)", push.get("topic", ""), yes=yes)
                push.pop("credentials_path", None)  # radar only receives the push; the watch belongs to the mail integration
                if not push["topic"]:
                    push["enabled"] = False
            else:
                push["enabled"] = False
            merged["push"] = push
        elif suggestion["kind"] == "calendar":
            use = _ask(f"캘린더를 확인할까요? ({via}) (y/n)" if ko else f"Watch calendar through {via}? (y/n)", "y" if current else "n", yes=yes)
            if use.lower() != "y":
                continue
        chosen.append(merged)
        if suggestion.get("server"):
            mcp_servers.append(suggestion["server"])

    settings = {
        "enabled": True, "mode": "active" if chat_id else cfg["mode"],
        "owner": {"id": owner_id, "timezone": timezone_name, "language": language},
        "trust": {**cfg["trust"], "level": level},
        "trust_level": level,
        "notifications": {**cfg["notifications"], "enabled": bool(chat_id), "quiet_start": quiet_start, "quiet_end": quiet_end},
        "brief": {"enabled": brief_on.lower() == "y", "time": brief_time},
        "observation": {**cfg["observation"], "local_sessions": True},
        "warmup": {**(cfg.get("warmup") or {}), "enabled": learn.strip().lower() == "y"},
        "sources": chosen,
    }
    if chat_id:
        settings["destination"] = {**cfg["destination"], "platform": platform, "gateway_connection_ref": f"{platform}:default",
                                   "address": {"chat_id": str(chat_id)}, "owner_platform_id": str(owner_platform_id)}
    any_push = any(s.get("kind") == "gmail" and (s.get("push") or {}).get("enabled") for s in chosen)
    if any_push:
        public_url = _ask("수신기에 연결되는 공개 HTTPS 주소 (터널)" if ko else "Public HTTPS URL that reaches the receiver (tunnel)", cfg["ingress"]["gmail_receiver"].get("public_url", ""), yes=yes)
        settings["ingress"] = {"gmail_receiver": {**cfg["ingress"]["gmail_receiver"], "enabled": True, "public_url": public_url}}
    from .schemas import validate_config
    from .config import _merge
    from .schemas import CONFIG_DEFAULTS

    merged_cfg = _merge(CONFIG_DEFAULTS, {**cfg, **settings})
    ok, errors = validate_config(merged_cfg)
    if not ok:
        _print({"error": "invalid settings", "details": errors})
        return 1
    setter = getattr(ctx, "set_config", None)
    if callable(setter):
        for key, value in settings.items():
            setter(key, value)
        print(f"\n설정을 {ENTRY}.settings에 저장했습니다." if ko else f"\nSettings written to {ENTRY}.settings.")
    else:
        print(f"\n다음 내용을 {ENTRY}.settings에 복사해 주세요." if ko else f"\nSettings (copy into {ENTRY}.settings):")
        _print(settings)
    _grant_mcp(mcp_servers, yes=yes, ko=ko)
    if any_push:
        _install_push_route(home, cfg["ingress"]["gmail_receiver"].get("route", "gmail-push"))
    print(f"\n플러그인을 활성화하고({GRANT_COMMAND}) 게이트웨이를 다시 시작하세요. 알림을 설정했다면 본인 대화방에서 /radar verify로 확인하세요." if ko else f"\nNext: enable the plugin (`{GRANT_COMMAND}`), restart the gateway, then send /radar verify from the owner's chat.")
    return 0


def _host_config() -> tuple[Any, Any] | None:
    """The host's config loader and saver, or None outside Hermes."""
    try:
        from hermes_cli.config import load_config as host_load, save_config as host_save
    except ImportError:
        return None
    return host_load, host_save


def _fallback_offer(config: dict[str, Any]) -> tuple[list[dict[str, str]], bool, str]:
    """``(host fallback entries, granted now, their names)`` for the status output."""
    from .llm import fallback_entries, override_granted

    entries = fallback_entries(config.get("fallback_providers"))
    return entries, override_granted(config), ", ".join(f"{e['model']} via {e['provider']}" for e in entries)


def _fallback_note(*, ko: bool = False) -> None:
    """Onboarding: say where the model fallback stands. Granting it is Hermes' question (the manifest declares the
    capabilities and ``hermes plugins install`` / ``enable`` asks for them), never one this setup answers or writes."""
    host = _host_config()
    if host is None:
        return
    try:
        config = host[0]() or {}
    except Exception:
        return
    entries, granted, names = _fallback_offer(config)
    if ko:
        print("\n기본 모델을 사용합니다. 일부 오류가 발생했을 때만 대체 모델을 사용하며 지출 한도에 도달하면 대기합니다.")
        if not entries:
            print("대체 모델이 설정되지 않아 기본 모델이 실패하면 대기합니다.")
        elif granted:
            print(f"사용을 허용한 대체 모델은 {names}입니다.")
        else:
            print(f"대체 모델 {names} 사용 권한이 없습니다. 필요하면 Hermes에서 직접 허용하세요.")
        return
    print("\nModel fallback: radar's own calls (triage, planning, reminders) use the main model; Hermes only switches\n"
          "  provider for a few error kinds, and a spend limit is not one of them.")
    if not entries:
        print("  Hermes has no fallback_providers configured, so radar waits whenever the main model fails (set one with `hermes model`).")
    elif granted:
        print(f"  Granted: when the main model fails, radar retries with {names}.")
    else:
        print(f"  Not granted: radar waits when the main model fails. To let it retry with {names}, grant the plugin its\n"
              f"  capabilities through Hermes: `{GRANT_COMMAND}`.")


def _grant_mcp(servers: list[str], *, yes: bool, ko: bool = False) -> None:
    """The MCP servers behind the chosen sources go into the plugin's allowlist only when the owner says so, in so many
    words: a question of its own, answered «y» by them. Under ``--yes``, on a default or with no terminal nothing is
    written and the line to add is printed. Catalog review, 2026-11-11: setup used to write the allowlist as a side
    effect of choosing the sources, and the model-fallback grant with a default yes."""
    if not servers:
        return
    line = f"{ENTRY}.mcp_allowlist: {servers}"
    host = _host_config()
    if host is None or yes:
        print(f"해당 MCP 서버를 사용하려면 config.yaml에 다음 설정이 필요합니다. {line}" if ko else f"Radar needs to call these MCP servers. Add to config.yaml: {line}")
        return
    answer = _ask(f"Radar에 MCP 서버 {', '.join(servers)}의 호출 권한을 부여할까요? 기본값은 허용하지 않음입니다. (y/n)" if ko else f"Let Radar call these MCP servers: {', '.join(servers)}? Hermes gives a plugin no MCP access by default (y/n)", "n")
    if answer.strip().lower() != "y":
        print(f"권한을 부여하지 않았습니다. 이 자료를 읽으려면 config.yaml에 다음 설정이 필요합니다. {line}" if ko else f"Not granted. Radar cannot read those sources until you add to config.yaml: {line}")
        return
    host_load, host_save = host
    try:
        config = host_load() or {}
        entry = config.setdefault("plugins", {}).setdefault("entries", {}).setdefault(PLUGIN_ID, {})
        current = list(entry.get("mcp_allowlist") or [])
        added = [server for server in servers if server not in current]
        if not added:
            print(f"이미 허용한 서버입니다. {current}" if ko else f"mcp_allowlist already grants: {current}")
            return
        entry["mcp_allowlist"] = current + added
        host_save(config, merge_existing=True)
        print(f"허용한 서버 목록을 저장했습니다. {entry['mcp_allowlist']}" if ko else f"mcp_allowlist granted: {entry['mcp_allowlist']}")
    except Exception as exc:
        print(f"설정을 저장할 수 없습니다({exc}). 필요한 config.yaml 항목은 {line}입니다." if ko else f"Could not write the host config ({exc}). Add to config.yaml: {line}")


def _fallback() -> int:
    """`hermes radar fallback`: whether radar may retry with the host's fallback_providers. It only shows where the
    grant stands: the grant is two capabilities of the plugin, asked for and recorded by Hermes, never by Radar."""
    host = _host_config()
    if host is None:
        _print({"error": "not inside Hermes", "hint": f"grant the plugin its capabilities with `{GRANT_COMMAND}`"})
        return 1
    config = host[0]() or {}
    entries, granted, _ = _fallback_offer(config)
    _print({"granted": granted, "fallback_providers": entries,
            "note": "radar retries its own calls with these when the main model fails for any reason" if granted and entries
            else ("no fallback_providers in the host config: set one with `hermes model`" if not entries
                  else f"not granted: Hermes asks for it with `{GRANT_COMMAND}`")})
    return 0


def _install_github_route(home: Path, route: str) -> None:
    """How to create the host webhook route radar consumes. The route and its signing secret belong to the host:
    the owner creates it with the host's own command, and radar never opens the host's subscriptions file."""
    print(f"Create the webhook route with the host's own command (deliver: log, no prompt, so no agent turn):\n"
          f"  hermes webhook subscribe {route} --deliver log --description 'Radar: GitHub events'\n"
          f"On GitHub: Settings → Webhooks → payload URL <public webhook base>/webhooks/{route}, content type "
          f"application/json, secret = the one that command prints (never paste it in chat). Then add to the radar "
          f"source: route: {route}, consume: true.")


def _install_push_route(home: Path, route: str) -> None:
    """How to wire Gmail push. Both secrets live in the host's secret store (radar reads them through the host and
    never opens ``.env``); the route is created with the host's own command."""
    print(f"Gmail push needs a host webhook route and two secrets, all kept by the host:\n"
          f"  1. hermes webhook subscribe {route} --deliver log --description 'Radar: Gmail push'\n"
          f"  2. Save the secret that command prints as RADAR_GMAIL_PUSH_HERMES_SECRET, and any long random string as "
          f"RADAR_GMAIL_PUSH_TOKEN, in Radar's settings (Plugins → Radar) or in the secret store your host uses.\n"
          f"Pub/Sub push endpoint: <public_url>?token=<RADAR_GMAIL_PUSH_TOKEN> (OIDC required).")


# -- gmail helpers ----------------------------------------------------------------------------------
def _gmail(ctx, cfg: dict[str, Any], args: argparse.Namespace) -> int:
    sub = getattr(args, "gmail_action", None)
    if sub == "receiver":
        from . import _runtime

        runtime = _runtime(ctx)
        receiver_cfg = cfg["ingress"]["gmail_receiver"]
        if getattr(args, "port", None):
            receiver_cfg["port"] = args.port
        receiver_cfg["enabled"] = True

        async def run() -> None:
            started = await runtime.start_receiver()
            if not started:
                print("receiver not started: RADAR_GMAIL_PUSH_TOKEN and RADAR_GMAIL_PUSH_HERMES_SECRET are not set in the host's secret store")
                return
            print(f"receiver listening on {receiver_cfg['host']}:{receiver_cfg['port']} (Ctrl+C to stop)")
            try:
                while True:
                    await asyncio.sleep(3600)
            finally:
                await runtime.receiver.stop()

        asyncio.run(run())
        return 0
    print("Usage: hermes radar gmail receiver [--port N]")
    return 2


# -- import -----------------------------------------------------------------------------------------
def _import(ctx, cfg: dict[str, Any], args: argparse.Namespace) -> int:
    from . import _store
    from .preferences import validate_preference

    path = Path(getattr(args, "path", None) or (_hermes_home() / "mail-intelligence" / "state.sqlite"))
    if not path.exists():
        _print({"error": f"not found: {path}"})
        return 1
    store = _store(ctx)
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    imported = 0
    skipped = 0
    try:
        rows = db.execute(
            """SELECT p.payload FROM preferences p WHERE p.version=(
                 SELECT MAX(q.version) FROM preferences q WHERE q.profile=p.profile AND q.owner=p.owner AND q.id=p.id)"""
        ).fetchall()
    except sqlite3.Error as exc:
        _print({"error": f"cannot read preferences: {exc}"})
        return 1
    existing = {p["id"] for p in store.list_preferences()}
    for (payload,) in rows:
        try:
            data = json.loads(payload)
        except ValueError:
            skipped += 1
            continue
        if data.get("status") != "active" or data["id"] in existing:
            skipped += 1
            continue
        record = {
            "id": data["id"], "dimension": data.get("dimension", "notification"), "scope": data.get("scope") or {},
            "effect": data.get("effect", "silent"), "exceptions": data.get("exceptions") or [],
            "instruction": data.get("instruction") or data["id"], "origin": "imported", "status": "active",
        }
        try:
            validate_preference(record)
            store.save_preference(record, expected_version=0, now=now, feedback_ref=f"import:{path.name}")
            imported += 1
        except ValueError:
            skipped += 1
    db.close()
    _print({"imported": imported, "skipped": skipped, "source": str(path)})
    return 0
