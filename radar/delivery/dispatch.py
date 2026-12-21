"""Turn pending proposals into outbox messages: an immediate notice per task for what cannot wait, and at each
summary slot one reminder in prose with the single most important decision (never an inventory)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4
import logging

from ..i18n import t
from ..models import TASK_TERMINAL, canonical_hash
from ..operations.native import mail_text
from ..trust import EMAIL_SEND, decision_like, needs_consent
from .cadence import _tz, deadline, digest_due, latest_moment, next_paced, paced, reminder_gap, stale, waking_window
from .context import thread_context
from .notice import DRAFT_INLINE, TASK_PREFIX, _esc, build_interrupt, build_notice, decision_buttons, mail_block
from .remind import fallback_text
from .snooze import deadline_of, later_button
from ..render.report import render_task_report

try:
    from hermes_constants import get_hermes_home  # type: ignore[import-not-found]
except ImportError:  # outside the host
    def get_hermes_home() -> Path:
        return Path.home() / ".hermes"

DESTINATION_ID = "configured:primary"
log = logging.getLogger(__name__)


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _deliverable(proposal: dict[str, Any], now: str) -> bool:
    after = (proposal.get("params") or {}).get("deliver_after") or ""
    return not after or after <= now


def _group_by_task(store: Any, proposals: list[dict[str, Any]]) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for proposal in proposals:
        task_id = proposal.get("task_id")
        if task_id:
            groups.setdefault(task_id, []).append(proposal)
    result = []
    for task_id, items in groups.items():
        try:
            task = store.get_task(task_id)
        except KeyError:
            continue
        if task.get("muted"):
            continue
        if task.get("status") in TASK_TERMINAL:  # settled: news may still go out, stale asks and steps never
            items = [p for p in items if p.get("operation_id") == "inform" or (p.get("params") or {}).get("owner_followup")]
            if not items:
                continue
        result.append((task, items))
    return result


def settled_questions(store: Any, task_id: str, limit: int = 4) -> list[dict[str, str]]:
    """What the owner already answered about this task (the question and their answer), newest first, so a message
    about what is still open never restates it as pending: on 2026-11-10 a reminder said «besides, the invoice is in
    the Foundation's name» two hours after the owner had answered that it was correct."""
    try:
        rows = store.list_proposals(task_id=task_id, limit=40, newest=True)
    except Exception:
        return []
    out: list[dict[str, str]] = []
    for row in rows:
        response = row.get("response") if isinstance(row.get("response"), dict) else {}
        if row.get("operation_id") not in ("ask", "check") or not row.get("responded_at") or response.get("auto"):
            continue
        option = str(response.get("option") or "")
        if not option:
            continue  # closed with the task or superseded: not an answer to this question
        label = next((str(o.get("label")) for o in row.get("options") or [] if isinstance(o, dict) and str(o.get("id")) == option), "")
        out.append({"question": str(row.get("title") or "")[:160], "answer": str(response.get("answer") or label or option)[:80]})
        if len(out) >= limit:
            break
    return out


def _destination_ok(store: Any) -> bool:
    try:
        store.destination(DESTINATION_ID)
        return True
    except KeyError:
        return False


def _in_progress(store: Any, task_id: str) -> list[str]:
    jobs = store.list_jobs(statuses=("queued", "running"), task_id=task_id, limit=5)
    return [str(job.get("kind") or "job") for job in jobs]


URGENCY_RANK = {"high": 0, "normal": 1, "low": 2}
_UNSET: Any = object()


def _rank_key(task: dict[str, Any], proposal: dict[str, Any]) -> tuple[int, str, str]:
    """Most urgent first, then the nearest deadline (none last), then the oldest."""
    return (URGENCY_RANK.get(str(proposal.get("urgency") or "normal"), 1), str(task.get("due_at") or "~"), str(proposal.get("created_at") or ""))


_decision_like = decision_like  # kept for callers that import it from here (preview, tests)


def _first_of_day(store: Any, config: dict[str, Any], now_dt: datetime) -> bool:
    last = _last_digest_at(store)
    if last is None:
        return True
    tz = _tz(config)
    return last.astimezone(tz).date() < now_dt.astimezone(tz).date()


def _task_reminded_at(store: Any) -> dict[str, datetime]:
    """When the owner was last sent a reminder (a digest row) about each task."""
    out: dict[str, datetime] = {}
    for row in store.list_outbox(limit=200):
        if row.get("kind") != "digest" or row.get("status") in ("failed", "cancelled", "expired"):
            continue
        task_id, at = row.get("task_id"), _parse(row.get("created_at"))
        if task_id and at and (task_id not in out or at > out[task_id]):
            out[task_id] = at
    return out


def _hold_for_cooldown(task_id: str, reminded: dict[str, datetime], answered: dict[str, datetime],
                       now_dt: datetime, cooldown: timedelta) -> bool:
    """Hold any owner-facing item (a decision or a piece of news) when this task was reminded within the cooldown
    and the owner has not responded to it since. A task that keeps re-planning — a question, then the same thing
    reframed as news — thus reaches the owner once, not again and again. It flows once they answer (a response
    newer than the last reminder) or the cooldown passes. Emergencies do not ride here; they interrupt as a "now"
    notice. The old gate only held tasks with a still-``sent`` decision, so a question that expired or was
    superseded (reframed) dropped out and let a near-duplicate through minutes later (2026-11-02, the TAR notice)."""
    last = reminded.get(task_id)
    if not cooldown or last is None or now_dt - last >= cooldown:
        return False
    response = answered.get(task_id)
    return response is None or response < last


def _owes_answer(task_id: str, owed: dict[str, datetime], answered: dict[str, datetime]) -> bool:
    """True while a question about this task sits in the owner's chat unanswered (sent, and no response since): the
    task gets no second message, cooldown or not, until they answer or the question decays (then the task sleeps).
    On 2026-11-03 the owner let "do you want to keep the eBay account?" lapse; a re-plan queued a variant, the 24 h
    cooldown released it the next night and they got "still pending… did you request the reset of 3 Nov yourself?"."""
    last = owed.get(task_id)
    if last is None:
        return False
    response = answered.get(task_id)
    return response is None or response < last


def select_reminder(store: Any, config: dict[str, Any], now_dt: datetime) -> dict[str, Any] | None:
    """What the next reminder carries, or None when none is due or nothing waits: the best-placed decisions
    (``notifications.reminder_items``, one by default), at most one piece of news, and the counts the text may mention.
    Paced (the default), a reminder is due at the moment :func:`next_paced` gives, or earlier (once ``reminder_gap_minutes``, if set,
    have passed since the last message) for a decision that cannot wait for it (see :func:`_pressing`); those go first.
    The assistant's own queued work never appears: it is not the owner's to decide."""
    notifications = config.get("notifications", {})
    if config.get("mode") != "active" or not notifications.get("enabled") or not _destination_ok(store):
        return None
    now = iso(now_dt)
    pending = [p for p in store.list_proposals(statuses=("pending",), limit=200) if p.get("batch_key") == "digest" and _deliverable(p, now)]
    if not pending:
        return None
    is_paced = paced(config)
    if not is_paced and not digest_due(now_dt, _last_digest_at(store), config):
        return None
    # One reminder per task at a time: a task with a question the owner has not answered does not get a second
    # reminder about a new decision until they answer (then it flows) or reminder_cooldown_hours has passed
    # (then it may nudge once more). Stops a churning task — several re-plans in an hour, each a variant of the
    # same thing — from pelting the owner. Real emergencies do not ride here; they interrupt as a "now" notice.
    sent_decisions = [p for p in store.list_proposals(statuses=("sent",), limit=200) if _decision_like(p)]
    cooldown = timedelta(hours=float((notifications.get("reminder_cooldown_hours") or 0)))
    reminded = _task_reminded_at(store) if cooldown else {}
    answered = {tid: _parse(at) for tid, at in store.task_last_owner_response().items()}
    owed: dict[str, datetime] = {}
    for p in sent_decisions:
        at = _parse(p.get("updated_at"))  # the moment it was sent
        if p.get("task_id") and at and (p["task_id"] not in owed or at > owed[p["task_id"]]):
            owed[p["task_id"]] = at
    decisions: list[tuple[dict[str, Any], dict[str, Any]]] = []
    news: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for task, items in _group_by_task(store, pending):
        if _hold_for_cooldown(task["id"], reminded, answered, now_dt, cooldown) or _owes_answer(task["id"], owed, answered):
            continue  # reminded within the cooldown, or a question of this task still unanswered: one notice per task, decision or news
        spoke = answered.get(task["id"])
        if spoke is not None and timedelta(0) <= now_dt - spoke < timedelta(minutes=AFTER_ANSWER_MINUTES):
            # They have just answered about this task: no reminder on its heels (what their answer leads to interrupts
            # on its own). Only what cannot wait half an hour still goes.
            items = [p for p in items if p.get("urgency") == "high"]
            if not items:
                continue
        for proposal in items:
            if needs_consent(config, task, proposal):
                decisions.append((task, proposal))
            elif proposal.get("operation_id") == "inform" and not stale(task, proposal, config, now_dt):
                news.append((task, proposal))  # news past its deadline is not told; decay expires it
    if not decisions and not news:
        return None
    decisions_due = True
    if is_paced:
        regular = next_reminder_at(store, config, now_dt, waiting=len(decisions) or 1)
        if regular is None:
            return None
        pressing = {proposal["id"]: moment for task, proposal in decisions
                    if (moment := _pressing(task, proposal, config, now_dt, regular)) is not None}
        # News presses too: a cancellation of this afternoon's meeting, a security alert, go out before the regular
        # reminder and, when no decision presses, alone — until 2026-11-03 news only rode behind a decision of its
        # task and a same-day cancellation went out ten hours after the meeting.
        pressing_news = {proposal["id"]: moment for task, proposal in news
                         if (moment := _pressing(task, proposal, config, now_dt, regular)) is not None}
        last = _last_contact_at(store)
        gap = reminder_gap(config)
        early = regular > now_dt
        if early and not ((pressing or pressing_news) and (last is None or last + gap <= now_dt)):
            return None
        decisions_due = not early or bool(pressing)
        decisions.sort(key=lambda pair: (pair[1]["id"] not in pressing, pressing.get(pair[1]["id"], now_dt), *_rank_key(*pair)))
        news.sort(key=lambda pair: (pair[1]["id"] not in pressing_news, pressing_news.get(pair[1]["id"], now_dt), *_rank_key(*pair)))
    else:
        decisions.sort(key=lambda pair: _rank_key(*pair))
        news.sort(key=lambda pair: _rank_key(*pair))
    count = max(1, int(notifications.get("reminder_items", 1) or 1))
    chosen = decisions[:count] if decisions_due else []
    if chosen:
        # One matter, one message: the other decisions waiting on the same task are asked with it, not one by one as
        # each is answered (the owner, 2026-12-12: «they are about the same thing, no follow-ups»).
        first = chosen[0][0]["id"]
        siblings = [pair for pair in decisions if pair[0]["id"] == first and pair not in chosen]
        chosen = (chosen + siblings)[:max(count, MATTER_DECISIONS)]
    if chosen:
        chosen_news = [pair for pair in news if pair[0]["id"] == chosen[0][0]["id"]][:1]
        items = [{"task": task, "decision": proposal, "news": [n for t_, n in chosen_news if t_["id"] == task["id"]],
                  "settled": settled_questions(store, task["id"])} for task, proposal in chosen]
    elif news:
        chosen_news = news[:1]
        items = [{"task": chosen_news[0][0], "decision": None, "news": [chosen_news[0][1]]}]
    else:
        return None
    return {
        "items": items, "decisions": [proposal for _, proposal in chosen], "news": [proposal for _, proposal in chosen_news],
        "backlog": len(decisions) - len(chosen) + len(sent_decisions), "first_of_day": _first_of_day(store, config, now_dt),
    }


def next_reminder_at(store: Any, config: dict[str, Any], now_dt: datetime, *, waiting: int | None = None) -> datetime | None:
    """When the next regular paced reminder is due (None with fixed slots). ``waiting`` defaults to the decisions
    pending for a reminder."""
    if not paced(config):
        return None
    if waiting is None:
        now = iso(now_dt)
        rows = [p for p in store.list_proposals(statuses=("pending",), limit=200) if p.get("batch_key") == "digest" and _deliverable(p, now)]
        waiting = sum(1 for task, items in _group_by_task(store, rows) for p in items if needs_consent(config, task, p)) or (1 if rows else 0)
    start, _ = waking_window(now_dt, config)
    return next_paced(now_dt, config, last_contact=_last_contact_at(store), reminders_in_window=_reminders_since(store, start),
                      waiting=waiting)


def _deadline(task: dict[str, Any], proposal: dict[str, Any], config: dict[str, Any], now_dt: datetime | None = None) -> datetime | None:
    """See :func:`radar.delivery.cadence.deadline`; kept for callers that import it from here."""
    return deadline(task, proposal, config)


def _pressing(task: dict[str, Any], proposal: dict[str, Any], config: dict[str, Any], now_dt: datetime, regular: datetime) -> datetime | None:
    """The moment by which this item has to reach the owner when the next regular reminder would be too late
    (or now, for one of high urgency); None when it can wait its turn. A deadline already past presses no more."""
    if proposal.get("urgency") == "high":
        return now_dt
    limit = deadline(task, proposal, config)
    if limit is None or limit <= now_dt:
        return None
    moment = latest_moment(limit, config)
    return moment if moment <= regular else None


def _parse(value: Any) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _last_contact_at(store: Any) -> datetime | None:
    """When the owner last got a message from Radar (a notice or a reminder, queued or sent)."""
    for row in store.list_outbox(limit=50):
        if row.get("kind") in ("notice", "digest") and row.get("status") not in ("failed", "cancelled", "expired"):
            return _parse(row.get("created_at"))
    return None


def _reminders_since(store: Any, start: datetime) -> int:
    since = iso(start)
    return sum(1 for row in store.list_outbox(limit=200)
               if row.get("kind") == "digest" and row.get("status") not in ("failed", "cancelled", "expired") and str(row.get("created_at") or "") >= since)


def build_reminder(selection: dict[str, Any], text: str, *, language: str, now_dt: datetime | None = None,
                   config: dict[str, Any] | None = None) -> dict[str, Any]:
    """The outbox payload of a reminder: the prose, one row of buttons per decision (numbered only when there are
    several) and «later» for the task when there is exactly one (shorter, or absent, when its deadline is close)."""
    decisions = [entry for entry in selection["items"] if entry.get("decision")]
    buttons: list[list[dict[str, str]]] = []
    for index, entry in enumerate(decisions, 1):
        row = decision_buttons(entry["decision"], language, index=index if len(decisions) > 1 else 0)
        if row:
            buttons.append(row)
    task_id = None
    if len(decisions) == 1:
        task_id = decisions[0]["task"]["id"]
        later = later_button(task_id, language, due_at=deadline_of(decisions[0]["task"], now_dt), now_dt=now_dt, config=config, prefix=TASK_PREFIX)
        if later:
            buttons.append([later])
    elif not decisions and selection["items"]:
        task_id = selection["items"][0]["task"]["id"]
        if selection.get("news"):  # a pure-news reminder (an invoice, a receipt): one tap to stop hearing about this sender
            buttons.append([{"label": t(language, "btn_mute"), "data": f"{TASK_PREFIX}:{task_id}:mute"[:64]}])
    # A mail step shows what it sends, in a reminder as in an interruption: the text and the files, never a bare «send it?».
    mail = [block for block in (mail_block(entry["decision"], entry.get("task"), language) for entry in decisions) if block]
    payload: dict[str, Any] = {
        "text": "\n\n".join([_esc(text), *mail]), "parse_mode": "HTML", "buttons": buttons, "kind": "digest",
        "proposal_ids": [entry["decision"]["id"] for entry in decisions], "news_ids": [p["id"] for p in selection.get("news") or []],
    }
    if task_id:
        payload["task_id"] = task_id
    return payload


def select_interrupts(store: Any, config: dict[str, Any], now_dt: datetime) -> list[dict[str, Any]]:
    """The immediate notices due now, one per task: ``{"task", "items", "decision", "news"}``, so the scheduler can
    have the model write each in prose (``text``) before :func:`dispatch` sends it. The decision is the first step
    the owner must take (a question, an approval), the news what just happened."""
    if config.get("mode") != "active" or not config.get("notifications", {}).get("enabled") or not _destination_ok(store):
        return []
    now = iso(now_dt)
    immediate = [p for p in store.list_proposals(statuses=("pending",), limit=200) if p.get("batch_key") == "now" and _deliverable(p, now)]
    out: list[dict[str, Any]] = []
    for task, items in _group_by_task(store, immediate):
        # The same order the keyboard numbers: questions first, then steps to approve, then a decision made in words.
        questions = [p for p in items if p.get("operation_id") in ("check", "ask")]
        steps = [p for p in items if p.get("operation_id") not in ("inform", "check", "ask") and needs_consent(config, task, p)]
        asks = [p for p in items if p.get("operation_id") == "inform" and (p.get("params") or {}).get("ask")]
        news = [p for p in items if p.get("operation_id") == "inform" and not (p.get("params") or {}).get("ask")]
        decisions = questions + steps + asks
        out.append({"task": task, "items": items, "decision": next(iter(decisions), None), "decisions": decisions[:MATTER_DECISIONS],
                    "news": news, "settled": settled_questions(store, task["id"])})
    return out


def dispatch(store: Any, config: dict[str, Any], now_dt: datetime, *, reminder: dict[str, Any] | None = _UNSET,
             interrupts: list[dict[str, Any]] | None = None) -> dict[str, int]:
    """Enqueue notices for deliverable proposals and, when a slot is due, the reminder. ``reminder`` is the selection
    from :func:`select_reminder` with its composed ``text`` (the scheduler writes it with the model first); when it is
    not given, the selection is made here and the text comes from the template. ``interrupts`` are the entries of
    :func:`select_interrupts` with their composed ``text``: an immediate notice with one goes out in prose, the others
    in the classic layout. Returns counts."""
    counts = {"notices": 0, "digests": 0, "proposals": 0}
    if config.get("mode") != "active" or not config.get("notifications", {}).get("enabled"):
        return counts
    if not _destination_ok(store):
        return counts
    now = iso(now_dt)
    language = config.get("owner", {}).get("language", "es")
    notifications = config.get("notifications", {})
    start_of_day = now_dt.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    sent_today = store.notification_count_since(iso(start_of_day))
    limit = int(notifications.get("daily_limit", 8))
    pending = [p for p in store.list_proposals(statuses=("pending",), limit=200) if _deliverable(p, now)]
    immediate = [p for p in pending if p.get("batch_key") == "now"]
    prose = {entry["task"]["id"]: str(entry.get("text") or "") for entry in interrupts or [] if entry.get("task") and entry.get("text")}
    asked = {entry["task"]["id"]: entry.get("decision") for entry in interrupts or [] if entry.get("task") and entry.get("text")}
    capped = 0  # notices in this run that count against the daily cap
    for task, items in _group_by_task(store, immediate):
        exempt = any((p.get("params") or {}).get("owner_followup") for p in items)  # answers to the owner's own approvals
        if not exempt and sent_today + capped + counts["digests"] >= limit:
            continue
        message = next((p.get("params", {}).get("message") for p in items if p.get("params", {}).get("message")), "")
        if prose.get(task["id"]) and asked.get(task["id"]):
            # The prose asks one thing, so the message carries that decision alone (and the news): the task's other
            # decisions ride the reminder. On 2026-11-10 an interruption asked one question over two identical rows of
            # buttons, one per check.
            one = str(asked[task["id"]].get("id") or "")
            rest = [p for p in items if p["id"] != one and (p.get("operation_id") != "inform" or (p.get("params") or {}).get("ask"))]
            for other in rest:
                try:
                    store.update_proposal(other["id"], now=now, batch_key="digest")
                except (KeyError, ValueError, RuntimeError):
                    pass
            items = [p for p in items if p not in rest]
        if prose.get(task["id"]):
            payload = build_interrupt(task, items, prose[task["id"]], language=language, now_dt=now_dt, config=config)
        else:
            payload = build_notice(task, items, language=language, message=message, context=thread_context(store, task["id"], config, now_dt=now_dt),
                                   now_dt=now_dt, config=config)
        payload["urgent"] = any(_urgent(p) for p in items)
        payload["protected"] = any((p.get("params") or {}).get("protected") for p in items)
        spoke = max((str((p.get("params") or {}).get("owner_at") or "") for p in items), default="")
        if spoke:
            payload["owner_at"] = spoke  # an answer to what the owner just said: it reaches them while they are there
        if all((p.get("params") or {}).get("own_doing") for p in items):
            payload["own_doing"] = True  # raised by Radar's own review or step in a chat task: it waits for the morning
        due = _earliest_deadline(task, items, config)
        if due is not None:
            payload["deadline"] = iso(due)  # what decides whether an urgent notice may cross quiet hours
        payload["exempt"] = exempt
        draft = next((p.get("params", {}).get("draft") for p in items if p.get("params", {}).get("draft")), "")
        if draft and len(draft) > DRAFT_INLINE:
            document = draft_document(task["id"], draft, language=language, now_dt=now_dt)
            if document:
                payload["document"] = document
        payload["in_progress"] = _in_progress(store, task["id"])
        key = "notice:" + canonical_hash({"task": task["id"], "proposals": sorted(p["id"] for p in items)})[:24]
        outbox_id = str(uuid4())
        created = store.enqueue_notification(
            outbox_id=outbox_id, destination_id=DESTINATION_ID, followup_id=None, proposal_id=None,
            notification_key=key, payload=payload, now=now, task_id=task["id"], kind="notice",
        )
        if created.get("created"):
            store.mark_proposals_sent([p["id"] for p in items], outbox_id, now)
            counts["notices"] += 1
            capped += 0 if exempt else 1
            counts["proposals"] += len(items)
    selection = select_reminder(store, config, now_dt) if reminder is _UNSET else reminder
    if selection and sent_today + capped < limit:
        text = str(selection.get("text") or "") or fallback_text(selection["items"], language)
        payload = build_reminder(selection, text, language=language, now_dt=now_dt, config=config)
        long_mail = next((mail_text(e["decision"], e.get("task")) for e in selection["items"] if e.get("decision")
                          and str(e["decision"].get("operation_id") or "") in EMAIL_SEND and len(mail_text(e["decision"], e.get("task"))) > DRAFT_INLINE), "")
        if long_mail and payload.get("task_id"):
            document = draft_document(payload["task_id"], long_mail, language=language, now_dt=now_dt)
            if document:
                payload["document"] = document  # the part that did not fit travels whole, as a file
        listed = payload["proposal_ids"] + payload["news_ids"]
        outbox_id = str(uuid4())
        key = "digest:" + canonical_hash({"at": now[:13], "proposals": sorted(listed)})[:24]
        created = store.enqueue_notification(
            outbox_id=outbox_id, destination_id=DESTINATION_ID, followup_id=None, proposal_id=None,
            notification_key=key, payload=payload, now=now, task_id=payload.get("task_id"), kind="digest",
        )
        if created.get("created"):
            store.mark_proposals_sent(listed, outbox_id, now)
            for news_id in payload["news_ids"]:  # news told is news seen: it asks nothing and holds nothing
                try:
                    store.respond_proposal(news_id, decision="declined", response={"ack": True, "auto": True, "digest": outbox_id}, now=now)
                except (KeyError, ValueError, RuntimeError):
                    pass
            counts["digests"] += 1
            counts["proposals"] += len(listed)
    return counts


def _urgent(proposal: dict[str, Any]) -> bool:
    """A high-urgency step the planner judged could not wait. In quiet hours it still only goes out when its deadline
    would be missed by waiting for the morning (the scheduler checks ``payload["deadline"]``) or it is a security flag."""
    params = proposal.get("params") or {}
    return proposal.get("urgency") == "high" and str(params.get("urgency") or "now") == "now"


def _earliest_deadline(task: dict[str, Any], items: list[dict[str, Any]], config: dict[str, Any]) -> datetime | None:
    moments = [moment for moment in (deadline(task, p, config) for p in items) if moment is not None]
    return min(moments) if moments else None


def draft_document(task_id: str, text: str, *, language: str, now_dt: datetime) -> dict[str, str] | None:
    """Write a drafted reply to a text file the transport can attach (Telegram messages are capped)."""
    try:
        folder = get_hermes_home() / "radar" / "reports"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"draft-{task_id[:8]}-{now_dt.strftime('%Y%m%d%H%M%S')}.txt"
        path.write_text(text, encoding="utf-8")
    except OSError:
        return None
    return {"path": str(path), "filename": "borrador.txt" if str(language).startswith("es") else "draft.txt", "caption": t(language, "draft_file")}


def report_document(store: Any, task: dict[str, Any], *, language: str, now_dt: datetime) -> dict[str, str] | None:
    """A standalone HTML report of the task (evidence, checklist, proposals, jobs) the transport can attach."""
    try:
        html = render_task_report(task, signals=store.signals_for_task(task["id"], limit=20), proposals=store.list_proposals(task_id=task["id"], limit=20),
                                  facts=store.list_facts(limit=20), jobs=store.list_jobs(task_id=task["id"], limit=10), language=language)
        folder = get_hermes_home() / "radar" / "reports"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"task-{task['id'][:8]}-{now_dt.strftime('%Y%m%d%H%M%S')}.html"
        path.write_text(html, encoding="utf-8")
    except Exception as exc:  # a report is a courtesy, never a reason to drop the notice
        log.debug("report not written: %s", exc)
        return None
    return {"path": str(path), "filename": "informe.html" if str(language).startswith("es") else "report.html", "caption": t(language, "report_file")}


def notify_job_result(store: Any, config: dict[str, Any], *, task_id: str, signal: dict[str, Any], now_dt: datetime,
                      message: str = "") -> bool:
    """Tell the owner how a step they approved ended, even when there is nothing left to decide.

    Bypasses the daily cap: the button answer promised a result. ``message`` is what the planner wrote for the owner
    after reading that result: when there is one it is the whole notice, in prose, as every other message is. On
    2026-11-11 a cancellation that hit a login wall came back as a block (the receipt quoted again, the checklist, five
    bullet points with an internal key in them) and never said what the planner had written: that it would retry by
    email code. A step that fell short is marked with ⚠️ whatever the prose says.
    """
    if config.get("mode") != "active" or not config.get("notifications", {}).get("enabled") or not _destination_ok(store):
        return False
    try:
        task = store.get_task(task_id)
    except KeyError:
        return False
    language = config.get("owner", {}).get("language", "es")
    meta = signal.get("meta") or {}
    status = str(meta.get("status") or "unknown")
    step = ""
    if meta.get("proposal_id"):
        try:
            step = store.get_proposal(meta["proposal_id"]).get("title", "")
        except KeyError:
            step = ""
    anomaly = str(meta.get("anomaly") or "")
    done = status == "succeeded" and not anomaly and (bool(meta.get("effects")) or str(meta.get("action_class") or "") != "external")
    headline = t(language, "approved_result_ok" if done else "approved_result_unknown" if status == "unknown" else "approved_result_failed", title=step or signal.get("title", ""))
    findings = list(meta.get("findings") or [])[:5] + [f"✔ {e}" for e in (meta.get("effects") or [])[:5]] + list(meta.get("refs") or [])[:3]
    if anomaly:
        findings.append(f"⚠ {anomaly}")
    prose = " ".join(str(message or "").split())
    told_at_once = not done and bool(meta.get("job_id")) and store.outbox_by_key(failure_key(meta["job_id"])) is not None
    if told_at_once and not prose:
        return False  # the failure was told when it happened and the plan has nothing to add
    if told_at_once:
        # The owner already knows it failed: this is the plan's word on what comes next, without saying it again.
        payload = build_interrupt(task, [], prose, language=language, now_dt=now_dt, config=config)
    elif prose:
        # What the owner approved and did not happen is said first, by the code and by its name: the planner's prose
        # may go straight to what comes next (2026-11-19: «the alert was verified, sending it by hand is pending»
        # after «back up and update» had done nothing).
        lead = "" if done or not step else t(language, "step_unverified" if status == "unknown" else "step_not_done", title=step) + " "
        payload = build_interrupt(task, [], prose if done else f"⚠️ {lead}{prose}", language=language, now_dt=now_dt, config=config)
    else:
        payload = build_notice(task, [], language=language, message=f"{headline}\n{signal.get('snippet') or ''}".strip(), findings=findings,
                               context=thread_context(store, task["id"], config, now_dt=now_dt), now_dt=now_dt, config=config)
    payload["urgent"] = not done
    payload["exempt"] = True
    if meta.get("proposal_id"):
        try:
            approved = store.get_proposal(meta["proposal_id"])
            if not (approved.get("response") or {}).get("auto"):
                payload["owner_at"] = str(approved.get("responded_at") or "")  # approved minutes ago: they are waiting to hear
        except KeyError:
            pass
    if task.get("kind") == "work_item" and status == "succeeded" and (meta.get("findings") or meta.get("effects")):
        document = report_document(store, task, language=language, now_dt=now_dt)
        if document:
            payload["document"] = document
    payload["in_progress"] = _in_progress(store, task["id"])
    created = store.enqueue_notification(
        outbox_id=str(uuid4()), destination_id=DESTINATION_ID, followup_id=None, proposal_id=None,
        notification_key=f"jobresult:{meta.get('job_id') or signal.get('id')}", payload=payload, now=iso(now_dt),
        task_id=task["id"], kind="notice",
    )
    return bool(created.get("created"))


def notify_answer_outcome(store: Any, config: dict[str, Any], *, task: dict[str, Any], signal: dict[str, Any], message: str, now_dt: datetime) -> bool:
    """Tell the owner what was done with what they said, once the plan made from their words is applied and leaves
    nothing else to put in front of them. On 2026-12-11 «ignore it», «I'll probably leave the project» and «ignore
    everything about that project» each closed a task a minute later without a word: they asked what was supposed to
    happen next. The plan's own sentence when it wrote one; otherwise what became of the task. Outside the daily cap."""
    if config.get("mode") != "active" or not config.get("notifications", {}).get("enabled") or not _destination_ok(store):
        return False
    language = config.get("owner", {}).get("language", "es")
    prose = " ".join(str(message or "").split())
    if not prose:
        closed = task.get("status") in TASK_TERMINAL
        prose = t(language, "answer_outcome_closed" if closed else "answer_outcome_kept", title=task.get("title") or "")
    payload = build_interrupt(task, [], prose, language=language, now_dt=now_dt, config=config)
    if task.get("status") in TASK_TERMINAL:
        payload["buttons"] = []  # nothing left to press on a task that is closed
    payload["exempt"] = True
    payload["answer_outcome"] = signal.get("id")
    payload["owner_at"] = str(signal.get("occurred_at") or iso(now_dt))
    created = store.enqueue_notification(
        outbox_id=str(uuid4()), destination_id=DESTINATION_ID, followup_id=None, proposal_id=None,
        notification_key=f"answered:{signal.get('id')}", payload=payload, now=iso(now_dt), task_id=task["id"], kind="notice",
    )
    return bool(created.get("created"))


def failure_key(job_id: Any) -> str:
    return f"jobfailed:{job_id}"


def notify_step_failed(store: Any, config: dict[str, Any], *, job: dict[str, Any], status: str, summary: str, now_dt: datetime,
                       offer: dict[str, Any] | None = None, tools: list[str] | None = None) -> str | None:
    """A step the owner ordered did not do its work: they are told the moment it ends, before any plan is made of it.

    The owner's rule (2026-12-11): «when a step fails you must tell me at once, when the failure happens». Until then
    the word came with the plan made from the result, minutes later, and not at all while the model was unavailable or
    its budget spent. This one needs no model: the step by its name and what the step itself said stopped it. What to
    do about it follows in the plan's own message. Returns the queued message's id, or None when nothing was queued."""
    if config.get("mode") != "active" or not config.get("notifications", {}).get("enabled") or not _destination_ok(store):
        return None
    try:
        task = store.get_task(job["task_id"])
        proposal = store.get_proposal(job["proposal_id"])
    except (KeyError, TypeError):
        return None
    if task.get("muted") or task.get("status") in TASK_TERMINAL:
        return None
    language = config.get("owner", {}).get("language", "es")
    lead = t(language, "step_unverified" if status == "unknown" else "step_not_done", title=proposal.get("title", ""))
    said = " ".join(str(summary or "").split())[:600]
    if tools:
        # The approval did not cover the connector the step needed: said in plain words, with the way out on a button.
        from ..jobs.firewall import tool_label

        said = f"{said} {t(language, 'step_needs_tool', tools=', '.join(dict.fromkeys(tool_label(tool) for tool in tools)))}".strip()
    payload = build_interrupt(task, [offer] if offer else [], f"⚠️ {lead} {said}".strip(), language=language, now_dt=now_dt, config=config)
    payload["urgent"] = True
    payload["exempt"] = True
    payload["job_failed"] = job["id"]
    if not (proposal.get("response") or {}).get("auto"):
        payload["owner_at"] = str(proposal.get("responded_at") or "")  # they approved it just now and are waiting to hear
    outbox_id = str(uuid4())
    created = store.enqueue_notification(
        outbox_id=outbox_id, destination_id=DESTINATION_ID, followup_id=None, proposal_id=None,
        notification_key=failure_key(job["id"]), payload=payload, now=iso(now_dt), task_id=task["id"], kind="notice",
    )
    return outbox_id if created.get("created") else None


def notify_unfulfilled(store: Any, config: dict[str, Any], *, task: dict[str, Any], owed: dict[str, Any], now_dt: datetime) -> bool:
    """Tell the owner, again, that something they asked for is still not done (``radar.pipeline.owed``). It carries
    the decisions of the task that are open, so the way forward is a button away, and the task's own buttons, so they
    can close or silence it: only they end these reminders. Outside the daily cap; quiet hours still hold."""
    if config.get("mode") != "active" or not config.get("notifications", {}).get("enabled") or not _destination_ok(store):
        return False
    language = config.get("owner", {}).get("language", "es")
    day = str(owed.get("ordered_at") or owed.get("failed_at") or "")[:10]
    lines = [t(language, "order_still_undone", day=day, title=owed.get("title") or task.get("title") or "")]
    if owed.get("reason"):
        lines.append(t(language, "order_still_undone_why", reason=owed["reason"]))
    open_steps = [p for p in store.list_proposals(statuses=("pending", "sent"), task_id=task["id"], limit=6)
                  if p.get("batch_key") != "auto" and decision_like(p)][:2]
    if not open_steps:
        lines.append(t(language, "order_still_undone_next"))
    payload = build_interrupt(task, open_steps, " ".join(lines), language=language, now_dt=now_dt, config=config)
    payload["exempt"] = True
    payload["unfulfilled_order"] = owed.get("proposal_id")
    created = store.enqueue_notification(
        outbox_id=str(uuid4()), destination_id=DESTINATION_ID, followup_id=None, proposal_id=None,
        notification_key=f"owed:{task['id']}:{iso(now_dt)[:13]}", payload=payload, now=iso(now_dt), task_id=task["id"], kind="notice",
    )
    return bool(created.get("created"))


RESEND_EVERY_MINUTES = 30
MATTER_DECISIONS = 2  # how many decisions of one task one message may carry (what the composer writes into one message)
AFTER_ANSWER_MINUTES = 30  # after the owner answers about a task, how long a reminder about that task waits


def resend_decision(store: Any, config: dict[str, Any], *, proposal: dict[str, Any], now_dt: datetime) -> bool:
    """Put a decision in front of the owner again, with its buttons: the chat model was asked to approve a step only
    they can approve, so the notice comes back to them instead of making them look for it. At most one per step every
    ``RESEND_EVERY_MINUTES``; outside the daily cap, because they have just asked for it in the chat."""
    if config.get("mode") != "active" or not config.get("notifications", {}).get("enabled") or not _destination_ok(store):
        return False
    task_id = proposal.get("task_id")
    if not task_id:
        return False
    try:
        task = store.get_task(task_id)
    except KeyError:
        return False
    language = config.get("owner", {}).get("language", "es")
    payload = build_interrupt(task, [proposal], f"{t(language, 'owner_required_resent')} {proposal.get('title') or ''}".strip(),
                              language=language, now_dt=now_dt, config=config)
    payload["urgent"] = True
    payload["exempt"] = True
    slot = int(now_dt.timestamp() // (RESEND_EVERY_MINUTES * 60))
    created = store.enqueue_notification(
        outbox_id=str(uuid4()), destination_id=DESTINATION_ID, followup_id=None, proposal_id=None,
        notification_key=f"owner-required:{proposal['id']}:{slot}", payload=payload, now=iso(now_dt), task_id=task["id"], kind="notice",
    )
    return bool(created.get("created"))


def _last_digest_at(store: Any) -> datetime | None:
    for row in store.list_outbox(limit=50):
        if row.get("kind") == "digest":
            try:
                return datetime.fromisoformat(str(row["created_at"]).replace("Z", "+00:00"))
            except ValueError:
                return None
    return None
