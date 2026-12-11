"""What the owner asked for and was not done is never left in silence, and a sleeping task wakes when it said it would."""
from __future__ import annotations

from datetime import timedelta

from conftest import NOW, active_config, verify_destination

from radar.jobs.runner import JobOutcome
from radar.jobs.service import enqueue_job_for_proposal, record_job_outcome
from radar.pipeline import decay
from radar.pipeline.owed import unfulfilled_order


def _iso(value):
    return value.isoformat().replace("+00:00", "Z")


def _ordered_step_that_failed(store, cfg, *, outcome=None):
    """The owner approves «cancel the subscription» and the step cannot log in (2026-11-11)."""
    now = _iso(NOW)
    store.create_task(task_id="t1", kind="purchase", title="Suscripción a 6 USD", summary="", entities={}, expectations=[], checklist=[], now=now)
    store.create_task_proposal(proposal_id="p1", task_id="t1", title="Cancelar la suscripción", reason_text="", action_class="external", operation_id="web.act",
                               params={}, options=[{"id": "cancelar", "label": "Cancelar"}, {"id": "no", "label": "No cancelar"}], urgency="normal",
                               expires_at=_iso(NOW + timedelta(days=3)), fingerprint="p1", now=now, batch_key="now")
    store.respond_proposal("p1", decision="accepted", response={"option": "cancelar", "actor": "telegram:7", "channel": "telegram"}, now=now)
    assert enqueue_job_for_proposal(store, cfg, proposal=store.get_proposal("p1"), option="cancelar", now_dt=NOW)
    claimed = store.claim_queued_jobs(now, _iso(NOW + timedelta(minutes=10)), 2)[0]
    record_job_outcome(store, cfg, job=claimed, outcome=outcome or JobOutcome("failed", summary="No pude entrar en la cuenta.", error="login wall"), now_dt=NOW)
    return store.get_task("t1")


def _notices(store):
    return [row for row in store.list_outbox(limit=20) if (row.get("payload") or {}).get("unfulfilled_order")]


def test_a_step_the_owner_approved_that_failed_is_owed_until_they_end_it(store):
    cfg = active_config()
    verify_destination(store)
    task = _ordered_step_that_failed(store, cfg)
    debt = unfulfilled_order(store, task)
    assert debt and debt["title"] == "Cancelar la suscripción" and "entrar" in debt["reason"]
    # Radar asks again (a new approval, to get in another way) and the owner does not answer for two days.
    asked = _iso(NOW + timedelta(minutes=30))
    store.create_task_proposal(proposal_id="p2", task_id="t1", title="Entrar con un código y cancelar", reason_text="", action_class="external", operation_id="web.act",
                               params={}, options=[{"id": "do", "label": "Cancelar"}, {"id": "no", "label": "No cancelar"}], urgency="normal",
                               expires_at=_iso(NOW + timedelta(days=5)), fingerprint="p2", now=asked, batch_key="digest")
    later = NOW + timedelta(hours=50)
    result = decay.run(store, cfg, later)
    assert result["parked"] == 0 and store.get_task("t1")["status"] != "snoozed"  # it never goes to sleep
    # A day without a word about it: the owner is told it is still not done, with the task's buttons.
    assert result["owed"] == 1
    [notice] = _notices(store)
    assert "Sigue sin hacerse" in notice["payload"]["text"] and "Cancelar la suscripción" in notice["payload"]["text"]
    assert notice["payload"]["exempt"] is True and notice["payload"]["buttons"]
    assert decay.run(store, cfg, later + timedelta(hours=1))["owed"] == 0  # once a day, not every tick
    assert decay.run(store, cfg, later + timedelta(hours=25))["owed"] == 1  # and again the next day, for as long as it takes


def test_only_the_owner_ends_it(store):
    from radar.delivery.responses import act_on_task, respond_to_proposal

    cfg = active_config()
    verify_destination(store)
    task = _ordered_step_that_failed(store, cfg)
    later = NOW + timedelta(hours=30)
    # «Remind me tomorrow» is respected until its moment, and no longer.
    assert act_on_task(store, cfg, task_id="t1", action="later", actor="telegram:7", now_dt=later)["outcome"] == "snoozed"
    assert decay.run(store, cfg, later + timedelta(minutes=5))["owed"] == 0
    assert decay.run(store, cfg, later + timedelta(days=2))["owed"] == 1
    # Saying no to the step ends it.
    store.create_task_proposal(proposal_id="p2", task_id="t1", title="Entrar con un código y cancelar", reason_text="", action_class="external", operation_id="web.act",
                               params={}, options=[{"id": "do", "label": "Cancelar"}, {"id": "no", "label": "No cancelar"}], urgency="normal",
                               expires_at=_iso(later + timedelta(days=9)), fingerprint="p2", now=_iso(later + timedelta(days=2)), batch_key="digest")
    assert respond_to_proposal(store, cfg, proposal_id="p2", option="no", actor="telegram:7", now_dt=later + timedelta(days=3))["outcome"] == "declined"
    assert unfulfilled_order(store, store.get_task("t1")) is None
    assert decay.run(store, cfg, later + timedelta(days=5))["owed"] == 0
    assert unfulfilled_order(store, {**task, "muted": True}) is None and unfulfilled_order(store, {**task, "status": "done"}) is None


def test_a_step_that_was_done_or_that_radar_chose_alone_owes_nothing(store):
    cfg = active_config()
    verify_destination(store)
    done = _ordered_step_that_failed(store, cfg, outcome=JobOutcome("succeeded", summary="Cancelada.", result={"effects": ["suscripción cancelada"]}))
    assert unfulfilled_order(store, done) is None
    now = _iso(NOW)
    store.create_task(task_id="t2", kind="purchase", title="Otra", summary="", entities={}, expectations=[], checklist=[], now=now)
    store.create_task_proposal(proposal_id="q1", task_id="t2", title="Mirar el recibo", reason_text="", action_class="read", operation_id="investigate",
                               params={}, options=[], urgency="normal", expires_at=_iso(NOW + timedelta(days=3)), fingerprint="q1", now=now)
    store.respond_proposal("q1", decision="accepted", response={"auto": True, "trust": "autonomous"}, now=now)
    assert enqueue_job_for_proposal(store, cfg, proposal=store.get_proposal("q1"), option="do", now_dt=NOW)
    job = next(j for j in store.claim_queued_jobs(now, _iso(NOW + timedelta(minutes=10)), 5) if j["task_id"] == "t2")
    record_job_outcome(store, cfg, job=job, outcome=JobOutcome("failed", error="out of turns"), now_dt=NOW)
    assert unfulfilled_order(store, store.get_task("t2")) is None


def test_a_parked_task_wakes_when_its_week_is_over_and_its_review_timer_can_be_set_again(store):
    cfg = active_config()
    now = _iso(NOW)
    store.create_task(task_id="t1", kind="purchase", title="Baja del seguro", summary="", entities={}, expectations=[], checklist=[], now=now)
    review = dict(followup_id="task:t1:review", goal_id="tasks", goal_title="Task reviews", reason="next_step", subject_key="task:t1",
                  expires_at=_iso(NOW + timedelta(days=60)), assumptions={"kind": "task_review", "task_id": "t1"}, task_id="t1")
    store.upsert_followup(**review, next_check_at=_iso(NOW + timedelta(days=1)), now=now)
    assert store.park_task("t1", until=_iso(NOW + timedelta(days=7)), now=now)  # cancels the timer
    # Until 2026-12-11 the cancelled timer stayed cancelled whatever a later plan asked for.
    store.upsert_followup(**review, next_check_at=_iso(NOW + timedelta(days=2)), now=now)
    assert store.claim_due_followups(_iso(NOW + timedelta(days=3)), 5) == []
    assert decay.wake(store, cfg, NOW + timedelta(days=6)) == 0  # still asleep
    woke_at = NOW + timedelta(days=7, minutes=1)
    assert decay.wake(store, cfg, woke_at) == 1
    task = store.get_task("t1")
    assert task["status"] == "open" and not task.get("snoozed_until")
    [due] = store.claim_due_followups(_iso(woke_at), 5)
    assert due["assumptions"] == {"kind": "task_review", "task_id": "t1"}
    assert decay.wake(store, cfg, woke_at) == 0  # its timer is live: not handed over twice


def test_a_backlog_wakes_a_few_at_a_time_and_what_is_owed_goes_first(store):
    cfg = active_config()
    verify_destination(store)
    _ordered_step_that_failed(store, cfg)
    now = _iso(NOW)
    for index in range(5):
        store.create_task(task_id=f"x{index}", kind="other", title=f"Tarea {index}", summary="", entities={}, expectations=[], checklist=[], now=now)
        store.park_task(f"x{index}", until=_iso(NOW + timedelta(days=1)), now=now)
    store.park_task("t1", until=_iso(NOW + timedelta(days=6)), now=now)  # asleep the longest: last by date, first by what is owed
    at = NOW + timedelta(days=8)
    assert decay.wake(store, cfg, at) == decay.WAKE_PER_RUN
    assert store.get_task("t1")["status"] == "open"
    assert len([1 for index in range(5) if store.get_task(f"x{index}")["status"] == "snoozed"]) == 5 - (decay.WAKE_PER_RUN - 1)


def test_a_failed_step_the_owner_ordered_is_told_the_moment_it_fails_before_any_plan(store):
    """The owner's rule, 2026-12-11: «when a step fails you must tell me at once, when the failure happens»."""
    from radar.delivery.dispatch import failure_key, notify_job_result

    cfg = active_config()
    verify_destination(store)
    _ordered_step_that_failed(store, cfg)  # no bundle processed, no model called: only the job's end was recorded
    job = store.list_jobs(task_id="t1")[0]
    told = store.outbox_by_key(failure_key(job["id"]))
    assert told and told["status"] == "pending" and told["kind"] == "notice"
    text = told["payload"]["text"]
    assert "No he podido hacer «Cancelar la suscripción»" in text and "No pude entrar en la cuenta." in text
    assert told["payload"]["urgent"] is True and told["payload"]["exempt"] is True
    # The plan made from the result adds what comes next and does not say the failure again; with nothing to add it says nothing.
    signal = next(s for s in store.list_signals() if s["kind"] == "job_result")
    assert notify_job_result(store, cfg, task_id="t1", signal=signal, now_dt=NOW) is False
    assert notify_job_result(store, cfg, task_id="t1", signal=signal, now_dt=NOW, message="Puedo entrar con un código a tu correo si me lo apruebas.") is True
    [latest] = [row for row in store.list_outbox(limit=10) if row["id"] != told["id"]]
    assert latest["payload"]["text"] == "Puedo entrar con un código a tu correo si me lo apruebas."


def test_a_step_radar_chose_alone_that_fails_is_not_an_alarm(store):
    from radar.delivery.dispatch import failure_key

    cfg = active_config()
    verify_destination(store)
    now = _iso(NOW)
    store.create_task(task_id="t2", kind="purchase", title="Otra", summary="", entities={}, expectations=[], checklist=[], now=now)
    store.create_task_proposal(proposal_id="q1", task_id="t2", title="Mirar el recibo", reason_text="", action_class="read", operation_id="investigate",
                               params={}, options=[], urgency="normal", expires_at=_iso(NOW + timedelta(days=3)), fingerprint="q1", now=now)
    store.respond_proposal("q1", decision="accepted", response={"auto": True, "trust": "autonomous"}, now=now)
    assert enqueue_job_for_proposal(store, cfg, proposal=store.get_proposal("q1"), option="do", now_dt=NOW)
    job = store.claim_queued_jobs(now, _iso(NOW + timedelta(minutes=10)), 5)[0]
    record_job_outcome(store, cfg, job=job, outcome=JobOutcome("failed", error="out of turns"), now_dt=NOW)
    assert store.outbox_by_key(failure_key(job["id"])) is None and not store.list_outbox(limit=5)
