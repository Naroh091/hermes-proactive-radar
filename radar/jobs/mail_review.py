"""Track a staged reply independently of the planner."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from typing import Any

from ..delivery.dispatch import notify_mail_review
from ..i18n import t
from ..models import TASK_TERMINAL
from ..providers.base import ProviderError
from ..providers.reviewed_mail import ACTION_ID
from ..sources.base import iso, parse_iso

log = logging.getLogger(__name__)
STATUS_GRACE = timedelta(minutes=5)


def _open_task(store: Any, task_id: str | None) -> dict[str, Any] | None:
    if not task_id:
        return None
    try:
        task = store.get_task(task_id)
    except KeyError:
        return None
    return task if task["status"] not in TASK_TERMINAL and not task.get("muted") else None


def publish_pending_review(store: Any, config: dict[str, Any], job: dict[str, Any], result: dict[str, Any],
                           now_dt: datetime) -> bool:
    now = iso(now_dt)
    if job.get("proposal_id"):
        try:
            proposal = store.get_proposal(job["proposal_id"])
            if proposal["status"] == "executing":
                store.set_proposal_status(proposal["id"], "unknown", now)
        except KeyError:
            return False
    task = _open_task(store, job.get("task_id"))
    if task is None:
        return False
    if task["status"] != "needs_user":
        store.set_task_status(task["id"], "needs_user", now=now, reason="mail_review_pending")
    language = config.get("owner", {}).get("language", "es")
    return notify_mail_review(store, config, task=task, key=f"mail-review:{job['id']}", now_dt=now_dt,
                              message=t(language, "mail_review_pending", url=result["refs"][0]),
                              expires_at=result["review_expires_at"])


def _offer_fresh_review(store: Any, job: dict[str, Any], task: dict[str, Any], approved: dict[str, Any],
                         language: str, now_dt: datetime) -> None:
    retry_id = f"review-{job['id']}"
    try:
        store.get_proposal(retry_id)
    except KeyError:
        pass
    else:
        return

    if not job.get("proposal_id"):
        return
    try:
        original = store.get_proposal(job["proposal_id"])
    except KeyError:
        return
    # A replacement is an entirely new owner decision, tied to the exact mail
    # parameters the owner reviewed. It never reuses the first job's consent.
    store.create_task_proposal(
        proposal_id=retry_id, task_id=task["id"], title=t(language, "mail_review_retry"),
        reason_text=t(language, "mail_review_expired"), action_class="external", operation_id="gmail.reply",
        params={"ask": True, "draft": approved["body"], "native": approved},
        options=original["options"], urgency="normal", expires_at=iso(now_dt + timedelta(days=1)),
        fingerprint=original.get("fingerprint") or retry_id, now=iso(now_dt), batch_key="now",
    )


def _review_receipt(rt: Any, job: dict[str, Any], approved: dict[str, Any]) -> str:
    result = job["result"]
    url = next(iter(result.get("refs") or []), "")
    action_id = str(result.get("review_action_id") or str(url)[-64:])
    provider = rt.write_provider("mail", account=approved["account"])
    if not ACTION_ID.fullmatch(action_id) or not callable(getattr(provider, "reply_review_status", None)):
        return "unverified"
    return provider.reply_review_status(action_id)


def check_due_reviews(rt: Any, now_dt: datetime) -> int:
    store = rt.store
    now = iso(now_dt)
    due_jobs = store.due_mail_reviews(now)
    if not due_jobs:
        return 0
    config = rt.config
    language = config.get("owner", {}).get("language", "es")
    settled = 0
    for job in due_jobs:
        try:
            approved = json.loads(job["prompt"])["params"]
            if not isinstance(approved, dict) or not isinstance(approved.get("account"), str) or not isinstance(approved.get("body"), str):
                raise ValueError("invalid approved mail parameters")
            status = _review_receipt(rt, job, approved)
        except ProviderError as exc:
            log.info("mail review %s status unavailable: %s", job["id"], exc)
            status = "pending"
        except (KeyError, TypeError, ValueError):
            status = "unverified"

        if status == "pending":
            due = parse_iso(job["review_due_at"])
            if due and now_dt < due + STATUS_GRACE:
                continue
            status = "unverified"

        task = _open_task(store, job.get("task_id"))
        if status == "completed":
            summary = "Browser approval completed"
        elif status == "expired":
            summary = t(language, "mail_review_expired")
            if task:
                _offer_fresh_review(store, job, task, approved, language, now_dt)
        else:
            summary = t(language, "mail_review_unverified")
            if task:
                notify_mail_review(store, config, task=task, key=f"mail-review-status:{job['id']}",
                                   now_dt=now_dt, message=summary)
        store.finish_mail_review(job["id"], status=status, summary=summary, now=now)
        settled += 1
    return settled
