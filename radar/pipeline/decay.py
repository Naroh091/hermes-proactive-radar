"""Decay instead of a treadmill.

A decision the owner does not answer used to live 72 hours and then be proposed again by the next re-plan, so the
same question came back three times a day. Now a decision unanswered for ``notifications.unanswered_hours`` (48)
expires as unanswered and its task is parked for a week (``snoozed``, review timers cancelled): nothing is asked
again until then, unless a new signal reopens the task, and the planner then sees what went unanswered. News that
was never delivered within a day, or stayed sent, simply stops being news.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from ..delivery.cadence import parse_moment, stale
from ..models import TASK_TERMINAL
from ..trust import decision_like
from .owed import unfulfilled_order

log = logging.getLogger(__name__)

UNANSWERED_HOURS = 48
NEWS_HOURS = 24
PARK_DAYS = 7
IDLE_HOURS = 24  # a task left with nothing open, running or scheduled for this long is in limbo
WAKE_PER_RUN = 3  # tasks handed back to their review per tick: a backlog wakes over the hour, not in one burst
OWED_EVERY_HOURS = 24  # how long the owner may go without a word about something they asked for that is not done


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _busy(store: Any, task_id: str) -> bool:
    """A task with another open or running step, or a job in flight, is not parked: it is still moving."""
    if store.list_proposals(statuses=("pending", "sent", "snoozed", "waiting", "accepted", "executing"), task_id=task_id, limit=1):
        return True
    return bool(store.list_jobs(statuses=("queued", "running"), task_id=task_id, limit=1))


def stale_news(store: Any, config: dict[str, Any], now_dt: datetime) -> list[str]:
    """Queued news whose deadline (the task's ``due_at``, or the end of a ``today`` day) passed while it waited: a
    meeting cancellation is worth nothing after the meeting. Expired as stale, never delivered (2026-11-03, 23:52)."""
    ids: list[str] = []
    for proposal in store.list_proposals(statuses=("pending",), limit=200):
        if proposal.get("operation_id") != "inform" or (proposal.get("params") or {}).get("ask"):
            continue
        try:
            task = store.get_task(proposal["task_id"])
        except KeyError:
            continue
        if stale(task, proposal, config, now_dt):
            ids.append(proposal["id"])
    return ids


def idle(store: Any, now_dt: datetime) -> dict[str, int]:
    """Tasks in limbo: open, with nothing proposed or in flight, no job running and no review date, for a day. The
    planner left them that way (a plan with no steps and no ``next_review_at``), so nothing would ever look at them
    again (nine such tasks on 2026-11-06, the oldest from 2026-10-20). The first time, the task gets a review now;
    if the review leaves it idle again, it sleeps a week like an unanswered one, and wakes to another review."""
    reviewed = parked = 0
    now = iso(now_dt)
    for task in store.idle_tasks(limit=50):
        updated = parse_moment(task.get("updated_at"))
        if updated is None or now_dt - updated < timedelta(hours=IDLE_HOURS):
            continue
        task_id = task["id"]
        seen = any(a.get("decision_code") == "idle_review" for a in store.list_audit(limit=30, subject_id=task_id))
        try:
            if seen and unfulfilled_order(store, task) is not None:
                continue  # owed to the owner: it stays awake and they keep hearing of it
            if seen:
                if not store.park_task(task_id, until=iso(now_dt + timedelta(days=PARK_DAYS)), now=now, reason="idle"):
                    continue
                parked += 1
                code, metadata = "parked_idle", {"until_days": PARK_DAYS}
            else:
                store.update_task(task_id, now=now, bump_version=False, next_review_at=now)
                reviewed += 1
                code, metadata = "idle_review", {"idle_hours": round((now_dt - updated).total_seconds() / 3600, 1)}
        except (KeyError, ValueError, RuntimeError) as exc:
            log.debug("idle task %s not handled: %s", task_id, exc)
            continue
        store.add_audit(
            audit_id=str(uuid4()), event_type="pipeline", subject_type="task", subject_id=task_id, correlation_id=None,
            actor_kind="scheduler", decision_code=code, metadata=metadata, now=now,
        )
    return {"reviewed": reviewed, "parked": parked}


def wake(store: Any, config: dict[str, Any], now_dt: datetime) -> int:
    """Hand back to its review every task whose sleep or review date is over and that no timer will look at.

    A parked task was promised a week of quiet and then another look; nothing kept the promise. Parking cancelled the
    task's review timer, the timer could never be set again, and the only code that read ``snoozed_until`` was the
    simulator: a parked task slept until a new signal happened to arrive. On 2026-12-11, 35 tasks were asleep past
    their date (a cancellation the owner had ordered, two data-erasure requests with legal deadlines) and 46 open
    tasks had a review date in the past. What the owner is owed an action on wakes first, then the nearest deadline."""
    now = iso(now_dt)
    due = store.tasks_owed_a_review(now, limit=100)
    if not due:
        return 0
    due.sort(key=lambda task: (0 if unfulfilled_order(store, task) else 1, str(task.get("due_at") or "~")))
    woken = 0
    for task in due[:WAKE_PER_RUN]:
        task_id = task["id"]
        try:
            if task.get("status") == "snoozed":
                store.set_task_status(task_id, "open", now=now, reason="woke")
            store.update_task(task_id, now=now, bump_version=False, snoozed_until=None, next_review_at=now)
            store.upsert_followup(
                followup_id=f"task:{task_id}:review", goal_id="tasks", goal_title="Task reviews", reason="next_step",
                subject_key=f"task:{task_id}", next_check_at=now, expires_at=iso(now_dt + timedelta(days=30)),
                assumptions={"kind": "task_review", "task_id": task_id}, now=now, task_id=task_id,
                timezone=config.get("owner", {}).get("timezone", "UTC"), rearm=True,
            )
        except (KeyError, ValueError, RuntimeError) as exc:
            log.warning("task %s not woken: %s", task_id, exc)
            continue
        woken += 1
        store.add_audit(
            audit_id=str(uuid4()), event_type="pipeline", subject_type="task", subject_id=task_id, correlation_id=None,
            actor_kind="scheduler", decision_code="woke", metadata={"was": task.get("status"), "since": task.get("snoozed_until") or task.get("next_review_at")}, now=now,
        )
    return woken


def owed(store: Any, config: dict[str, Any], now_dt: datetime) -> int:
    """The owner's rule: what they asked for and was not done is never left in silence. Every such task gets a word at
    least once a day, whatever the plan said and whatever else was decided to spare them notices, until they close it,
    silence it, say no, or it is done. A «remind me later» of theirs is respected until its moment."""
    from ..delivery.dispatch import notify_unfulfilled

    hours = float((config.get("notifications") or {}).get("unfulfilled_hours") or OWED_EVERY_HOURS)
    told = 0
    for task in store.tasks_with_ordered_steps():
        waiting = parse_moment(task.get("snoozed_until"))
        if task.get("status") == "snoozed" and str(task.get("closed_reason") or "") == "owner_snoozed" and waiting is not None and waiting > now_dt:
            continue
        if store.list_jobs(statuses=("queued", "running"), task_id=task["id"], limit=1):
            continue  # it is being tried right now: its result will speak
        debt = unfulfilled_order(store, task)
        if debt is None:
            continue
        last = parse_moment(store.last_notice_at(task["id"]))
        if last is not None and now_dt - last < timedelta(hours=hours):
            continue
        try:
            if notify_unfulfilled(store, config, task=task, owed=debt, now_dt=now_dt):
                told += 1
                store.add_audit(
                    audit_id=str(uuid4()), event_type="pipeline", subject_type="task", subject_id=task["id"], correlation_id=None,
                    actor_kind="scheduler", decision_code="owed_reminder", metadata={"step": debt["title"][:120], "ordered_at": debt["ordered_at"]}, now=iso(now_dt),
                )
        except Exception as exc:
            log.warning("owed reminder for %s not sent: %s", task["id"], exc)
    return told


def run(store: Any, config: dict[str, Any], now_dt: datetime) -> dict[str, int]:
    notifications = config.get("notifications") or {}
    hours = float(notifications.get("unanswered_hours") or UNANSWERED_HOURS)
    now = iso(now_dt)
    result = store.decay_proposals(now, unanswered_before=iso(now_dt - timedelta(hours=hours)), news_before=iso(now_dt - timedelta(hours=NEWS_HOURS)))
    outdated = store.expire_proposals_by_id(stale_news(store, config, now_dt), now=now, reason="stale_news")
    parked = 0
    siblings = 0
    for task_id in result["task_ids"]:
        try:
            task = store.get_task(task_id)
        except KeyError:
            continue
        # The decisions queued behind the one the owner ignored share its fate: a variant of an unanswered question,
        # released a day later as «sigue pendiente», is what the owner got on 2026-11-04 about eBay. They expire as
        # unanswered too (the planner sees them as such), and the task, no longer busy, can sleep.
        behind = [p["id"] for p in store.list_proposals(statuses=("pending", "snoozed"), task_id=task_id, limit=20)
                  if p.get("batch_key") != "auto" and decision_like(p)]
        siblings += store.expire_proposals_by_id(behind, now=now, reason="unanswered")
        if task.get("status") in TASK_TERMINAL or task.get("muted") or _busy(store, task_id):
            continue
        if unfulfilled_order(store, task) is not None:
            continue  # what the owner asked for and is not done never goes to sleep (see ``owed``)
        try:
            if store.park_task(task_id, until=iso(now_dt + timedelta(days=PARK_DAYS)), now=now):
                parked += 1
                store.add_audit(
                    audit_id=str(uuid4()), event_type="pipeline", subject_type="task", subject_id=task_id, correlation_id=None,
                    actor_kind="scheduler", decision_code="parked_unanswered", metadata={"until_days": PARK_DAYS, "hours": hours}, now=now,
                )
        except (KeyError, ValueError, RuntimeError) as exc:
            log.debug("task %s not parked: %s", task_id, exc)
    limbo = idle(store, now_dt)
    return {"unanswered": len(result["unanswered"]) + siblings, "stale_news": len(result["stale_news"]) + outdated, "parked": parked,
            "idle_reviewed": limbo["reviewed"], "idle_parked": limbo["parked"],
            "woken": wake(store, config, now_dt), "owed": owed(store, config, now_dt)}
