"""What the owner told Radar to do and has not been done.

The owner's rule (2026-12-11, in capitals): a task on which they asked for an action that was not completed is never
left in silence. On 2026-11-11 they answered «cancel it» and approved cancelling a subscription; the step could not
log in, a new approval went unanswered for 48 hours, the task was parked and never woke, and the renewal was charged
a month later.

Nothing is stored for this: it is read from what happened, so it also holds for every task that predates the rule.
A task owes an action when the last step the owner ordered (approved with a button, or started by Radar from their
answer) that ran did not do its work, and they have not said no to it since. Only the owner ends it: by closing or
muting the task, by declining, or by the step finally being done.
"""
from __future__ import annotations

from typing import Any

from ..models import TASK_TERMINAL

NOT_ORDERS = ("ask", "check", "inform")


def job_fell_short(job: dict[str, Any]) -> bool:
    """A finished job that did not do what its step was for: it failed, something cut it short (its ``error`` holds
    the anomaly: out of turns, a login wall), or an external step reports no effect."""
    if str(job.get("status") or "") in ("queued", "running"):
        return False
    if str(job.get("status") or "") != "succeeded" or str(job.get("error") or "").strip():
        return True
    result = job.get("result") if isinstance(job.get("result"), dict) else {}
    return str(job.get("action_class") or "") == "external" and not result.get("effects")


def ordered_step(proposal: dict[str, Any]) -> bool:
    """A step the owner ordered: approved with a button, or started by Radar from their answer."""
    if proposal.get("operation_id") in NOT_ORDERS or not proposal.get("responded_at"):
        return False
    response = proposal.get("response") if isinstance(proposal.get("response"), dict) else {}
    if response.get("task_action"):
        return False  # «remind me later» on the whole task, not a yes to this step
    return not response.get("auto") or bool((proposal.get("params") or {}).get("owner_ordered"))


def unfulfilled_order(store: Any, task: dict[str, Any]) -> dict[str, Any] | None:
    """The step the owner ordered on this task that ran and was not done: its title, when they ordered it and why it
    fell short. None when nothing is owed."""
    if not task or task.get("status") in TASK_TERMINAL or task.get("muted"):
        return None
    task_id = task["id"]
    proposals = {p["id"]: p for p in store.list_proposals(task_id=task_id, limit=120, newest=True)}
    last: dict[str, Any] | None = None
    for job in store.list_jobs(task_id=task_id, limit=60):
        proposal = proposals.get(str(job.get("proposal_id") or ""))
        if proposal is None or not ordered_step(proposal) or str(job.get("status") or "") in ("queued", "running"):
            continue
        if last is None or str(job.get("finished_at") or job.get("created_at") or "") > str(last["job"].get("finished_at") or last["job"].get("created_at") or ""):
            last = {"job": job, "proposal": proposal}
    if last is None or not job_fell_short(last["job"]):
        return None
    since = str(last["job"].get("finished_at") or last["job"].get("created_at") or "")
    for proposal in proposals.values():
        response = proposal.get("response") if isinstance(proposal.get("response"), dict) else {}
        said_no = proposal.get("status") == "declined" and not response.get("auto") and not response.get("own_words") and not response.get("ack")
        if said_no and proposal.get("operation_id") not in ("inform", "check") and str(proposal.get("responded_at") or "") > since:
            return None  # the owner declined a step of this task after the failure: they no longer want it
    job = last["job"]
    return {"task_id": task_id, "proposal_id": last["proposal"]["id"], "title": str(last["proposal"].get("title") or ""),
            "ordered_at": str(last["proposal"].get("responded_at") or ""), "failed_at": since,
            "reason": " ".join(str(job.get("result_summary") or job.get("error") or "").split())[:400]}
