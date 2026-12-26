"""Standalone HTML report for one task: no external assets, no scripts."""
from __future__ import annotations

import html
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from ..i18n import language_of, t
from ..pipeline.checklists import display_items

_KO = {
    "trip": "여행", "purchase": "구매", "work_item": "업무", "commitment": "약속",
    "check": "확인", "routine": "반복 일정", "other": "메모", "email": "메일",
    "calendar": "캘린더", "session_turn": "대화", "owner": "본인", "source": "출처",
    "open": "미완료", "active": "진행 중", "in_progress": "진행 중", "waiting": "응답 대기",
    "needs_user": "내 결정이 필요한 일", "snoozed": "나중에 보기", "done": "완료", "closed": "종료",
    "pending": "대기 중", "queued": "실행 대기", "sent": "전달됨", "draft": "초안",
    "approved": "승인됨", "accepted": "수락됨", "declined": "거절됨", "rejected": "거절됨",
    "cancelled": "취소됨", "withdrawn": "철회됨", "expired": "기한 지남", "unknown": "미확인",
    "running": "실행 중", "succeeded": "성공", "completed": "완료", "failed": "실패",
    "investigate": "조사", "act": "실행", "verify": "검증", "read": "조회",
}


def _local_time(value: Any, tz: str) -> str:
    raw = str(value or "")
    try:
        if len(raw) == 10:  # a date-only event has no time to convert
            return datetime.strptime(raw, "%Y-%m-%d").strftime("%Y년 %m월 %d일")
        stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return stamp.astimezone(ZoneInfo(tz)).strftime("%Y년 %m월 %d일 %H:%M %Z")
    except (ValueError, KeyError, TypeError):
        return raw


_CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#1d2330;--muted:#5d6675;--accent:#2f6feb;--ok:#1f9d55;--warn:#d97706;--bad:#dc2626;--line:#e5e8ee}
@media (prefers-color-scheme:dark){:root{--bg:#0f1218;--card:#171b24;--ink:#e6e9ef;--muted:#9aa3b2;--line:#2a3140}}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,Segoe UI,Roboto,sans-serif;padding:16px}
main{max-width:860px;margin:0 auto}.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin-bottom:14px}
h1{font-size:22px;margin:0 0 6px}h2{font-size:15px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;margin:0 0 10px}
.meta{color:var(--muted);font-size:13px}ul{padding-left:18px;margin:6px 0}li{margin:3px 0}
.status{display:inline-block;padding:2px 8px;border-radius:999px;font-size:12px;background:var(--line)}
.done{color:var(--ok)}.missing{color:var(--bad)}.unknown{color:var(--muted)}.not_applicable{color:var(--muted);text-decoration:line-through}
.signal{border-left:3px solid var(--accent);padding-left:10px;margin:8px 0}.signal small{color:var(--muted)}
pre{white-space:pre-wrap;background:var(--bg);padding:10px;border-radius:8px;font-size:13px}
"""


def _e(value: Any) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def render_task_report(
    task: dict[str, Any], *, signals: list[dict[str, Any]], proposals: list[dict[str, Any]], facts: list[dict[str, Any]],
    jobs: list[dict[str, Any]] | None = None, language: str = "es", tz: str = "UTC",
) -> str:
    ko = language_of(language) == "ko"

    def label(value: Any) -> str:
        return _e(_KO.get(str(value), value) if ko else value)

    def stamp(value: Any) -> str:
        return _e(_local_time(value, tz) if ko else str(value)[:16])

    parts = [
        f"<!doctype html><html lang='{language_of(language)}'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
        f"<title>{_e(task.get('title'))}</title><style>{_CSS}</style></head><body><main>",
        "<div class='card'>",
        f"<h1>{_e(task.get('title'))}</h1>",
        f"<div class='meta'>{_e(t(language, 'task_label'))} · {label(task.get('kind'))} · <span class='status'>{label(task.get('status'))}</span>"
        + (f" · {_e(t(language, 'due'))}: {stamp(task.get('due_at'))}" if task.get("due_at") else "") + "</div>",
        f"<p>{_e(task.get('summary'))}</p>",
        "</div>",
    ]
    checklist = [c for c in task.get("checklist") or [] if isinstance(c, dict)]
    if checklist:
        parts.append(f"<div class='card'><h2>{_e(t(language, 'checklist'))}</h2><ul>")
        for item in display_items(checklist, language):
            parts.append(f"<li class='{_e(item.get('status'))}'>{_e(item.get('item'))}"
                         + (f" <small>— {_e(item.get('note'))}</small>" if item.get("note") else "") + "</li>")
        parts.append("</ul></div>")
    if proposals:
        parts.append(f"<div class='card'><h2>{_e(t(language, 'proposals'))}</h2><ul>")
        for proposal in proposals:
            parts.append(f"<li><b>{_e(proposal.get('title'))}</b> <span class='status'>{label(proposal.get('status'))}</span>"
                         + (f"<br><small>{_e(proposal.get('reason_text'))}</small>" if proposal.get("reason_text") else "") + "</li>")
        parts.append("</ul></div>")
    if jobs:
        parts.append(f"<div class='card'><h2>{'실행 기록' if ko else 'Jobs'}</h2><ul>")
        for job in jobs:
            parts.append(f"<li><span class='status'>{label(job.get('status'))}</span> {label(job.get('kind'))}"
                         + (f"<pre>{_e(job.get('result_summary'))}</pre>" if job.get("result_summary") else "") + "</li>")
        parts.append("</ul></div>")
    if signals:
        parts.append(f"<div class='card'><h2>{_e(t(language, 'findings'))}</h2>")
        for signal in signals:
            meta = signal.get("meta") or {}
            parts.append(f"<div class='signal'><b>{_e(signal.get('title'))}</b><br><small>{label(signal.get('kind'))} · {stamp(signal.get('occurred_at'))}"
                         + (f" · {_e(meta.get('sender'))}" if meta.get("sender") else "") + f" · {label(signal.get('role', ''))}</small>"
                         + (f"<p>{_e(signal.get('snippet'))}</p>" if signal.get("snippet") else "") + "</div>")
        parts.append("</div>")
    if facts:
        parts.append(f"<div class='card'><h2>{'확인된 사실' if ko else 'Facts'}</h2><ul>")
        for fact in facts[:20]:
            parts.append(f"<li>{_e(fact.get('key'))}: {_e(fact.get('value'))}</li>")
        parts.append("</ul></div>")
    parts.append(f"<p class='meta'>{_e(t(language, 'report_title'))} · {_e(task.get('id'))}</p></main></body></html>")
    return "".join(parts)
