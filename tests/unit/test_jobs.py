from __future__ import annotations

import asyncio
import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

from conftest import NOW, config

from radar.jobs.runner import JobOutcome, JobRunner, build_argv, extract_final_json, parse_stream
from radar.jobs.service import enqueue_job_for_proposal, job_block_reason, record_job_outcome, release_orphans
from radar.scheduler import Scheduler
from radar.trust import may_auto_run
from radar.reversibility import classify, validate_no_automerge


def test_parse_stream_and_final_json():
    stdout = "\n".join([
        json.dumps({"type": "message", "text": "working"}),
        json.dumps({"type": "result", "text": 'Done.\n{"summary": "Found 3 hotels", "findings": ["a"], "refs": ["https://x"], "proposed_reply": "", "next_steps": [], "confidence": 0.8, "effects": []}', "session_id": "sess-1", "exit_code": 0}),
    ])
    record = parse_stream(stdout)
    assert record["session_id"] == "sess-1"
    final = extract_final_json(record["text"])
    assert final["summary"] == "Found 3 hotels" and final["refs"] == ["https://x"]
    assert extract_final_json("no json here {not: valid}") is None
    argv = build_argv(hermes_bin="hermes", max_turns=5, workdir="/repo", toolsets=["web"], skills=["s"], model=None)
    assert argv[:5] == ["hermes", "chat", "--query-file", "-", "--oneshot"]
    # The gateway rejects --run-budget and --worktree for a programmatic chat; a code job runs in --in.
    assert "--run-budget" not in argv and "--worktree" not in argv and argv[argv.index("--in") + 1] == "/repo"


def test_runner_with_fake_spawn_handles_success_timeout_and_missing_result():
    async def ok(argv, stdin, timeout):
        assert "Investigar" in stdin
        return 0, json.dumps({"type": "result", "text": '{"summary": "hecho", "findings": [], "refs": [], "proposed_reply": "", "next_steps": [], "confidence": 1, "effects": []}', "session_id": "s"}), ""

    async def slow(argv, stdin, timeout):
        raise asyncio.TimeoutError()

    async def empty(argv, stdin, timeout):
        return 1, "", "boom"

    job = {"id": "j", "prompt": "Investigar", "workdir": None}
    assert asyncio.run(JobRunner(spawn=ok, max_seconds=10).run(job)).status == "succeeded"
    assert asyncio.run(JobRunner(spawn=slow, max_seconds=10).run(job)).status == "timed_out"
    failed = asyncio.run(JobRunner(spawn=empty, max_seconds=10).run(job))
    assert failed.status == "failed" and "boom" in failed.error


def test_enqueue_job_and_record_outcome_produce_signal(store):
    cfg = config(workspaces={"org/app": "/tmp/app"}, limits={"jobs_per_day": 1})
    now = "2026-10-19T10:00:00Z"
    store.create_task(task_id="t1", kind="work_item", title="Bug en login", summary="500 al entrar", entities={"repo": "org/app"}, expectations=[], checklist=[], now=now)
    store.create_task_proposal(proposal_id="p1", task_id="t1", title="Investigar el bug", reason_text="hay traza", action_class="read", operation_id="investigate",
                               params={}, options=[], urgency="normal", expires_at="2026-10-22T10:00:00Z", fingerprint="fp", now=now)
    store.respond_proposal("p1", decision="accepted", response={"option": "do"}, now=now)
    job = enqueue_job_for_proposal(store, cfg, proposal=store.get_proposal("p1"), option="do", now_dt=NOW)
    assert job["workdir"] == "/tmp/app" and job["worktree"] == 1 and "Bug en login" in job["prompt"] and "read-only" in job["prompt"]
    assert store.get_proposal("p1")["status"] == "executing" and store.get_task("t1")["status"] == "in_progress"
    assert enqueue_job_for_proposal(store, cfg, proposal=store.get_proposal("p1"), option="do", now_dt=NOW) is None  # one active job per task
    claimed = store.claim_queued_jobs(now, "2026-10-19T10:10:00Z", 2)[0]
    outcome = JobOutcome("succeeded", summary="Causa: null pointer", result={"findings": ["x"], "refs": ["PR #1"], "proposed_reply": "Hola"}, session_ref="sess")
    assert record_job_outcome(store, cfg, job=claimed, outcome=outcome, now_dt=NOW)
    signal = store.list_signals(kind="job_result")[0]
    assert signal["group_key"] == "task:t1" and signal["meta"]["refs"] == ["PR #1"] and signal["triage_status"] == "pending"
    assert store.get_proposal("p1")["status"] == "succeeded" and store.get_job(claimed["id"])["status"] == "succeeded"


def test_trust_and_reversibility_rules():
    balanced = {"level": "balanced", "overrides": {}, "auto_external": []}
    assert may_auto_run(balanced, "read") and may_auto_run(balanced, "local") and not may_auto_run(balanced, "external", operation_id="gmail.send_email")
    cautious = {"level": "cautious", "overrides": {"work_item": {"local": "auto"}}, "auto_external": []}
    assert not may_auto_run(cautious, "local") and may_auto_run(cautious, "local", kind="work_item")
    autonomous = {"level": "autonomous", "overrides": {}, "auto_external": ["gmail.reply", "github.comment"]}
    assert may_auto_run(autonomous, "external", operation_id="github.comment")  # a listed non-email external runs unattended
    assert not may_auto_run(autonomous, "external", operation_id="gmail.reply")  # email never auto, whatever auto_external lists
    assert not may_auto_run(autonomous, "external", operation_id="payments.charge")
    assert classify("github.open_pr") == "local" and classify("gmail.send_email") == "external" and classify("gmail.create_draft") == "external" and classify("whatever") == "external"
    try:
        validate_no_automerge("github.open_pr", {"auto_merge": True})
        assert False
    except ValueError:
        pass


def test_trust_guide_explains_every_level_in_both_languages():
    from radar.trust import guide_text, level_summary

    for language in ("es", "en"):
        text = guide_text(language)
        assert all(level in text for level in ("cautious", "balanced", "autonomous"))
        assert "read" in text and "local" in text and "external" in text
        assert "auto_external" in level_summary("autonomous", language)
    assert guide_text("fr") == guide_text("en")


def test_profile_secret_scope_binds_only_when_multiplexing_and_unscoped(tmp_path, monkeypatch):
    import sys
    import types

    from radar import hostscope

    calls = []
    fake = types.ModuleType("agent.secret_scope")
    state = {"scope": None, "multiplex": True}
    fake.is_multiplex_active = lambda: state["multiplex"]
    fake.current_secret_scope = lambda: state["scope"]
    fake.build_profile_secret_scope = lambda home: {"HERMES_CODEX_BASE_URL": "x", "home": str(home)}

    def set_secret_scope(secrets, *, profile_home=None):
        calls.append(("set", profile_home, secrets["home"]))
        state["scope"] = secrets
        return "tok"

    def reset_secret_scope(token):
        calls.append(("reset", token))
        state["scope"] = None

    fake.set_secret_scope = set_secret_scope
    fake.reset_secret_scope = reset_secret_scope
    monkeypatch.setitem(sys.modules, "agent", types.ModuleType("agent"))
    monkeypatch.setitem(sys.modules, "agent.secret_scope", fake)
    hostscope._cache.clear()
    with hostscope.profile_secret_scope(tmp_path):
        assert state["scope"]["HERMES_CODEX_BASE_URL"] == "x"
        with hostscope.profile_secret_scope(tmp_path):  # already scoped: no second bind
            pass
    assert calls == [("set", str(tmp_path), str(tmp_path)), ("reset", "tok")]
    state["multiplex"] = False
    with hostscope.profile_secret_scope(tmp_path):
        assert state["scope"] is None
    assert len(calls) == 2


def _finish(store, cfg, at):
    from datetime import timedelta as _td

    claimed = store.claim_queued_jobs(at.isoformat().replace("+00:00", "Z"), (at + _td(minutes=10)).isoformat().replace("+00:00", "Z"), 2)[0]
    record_job_outcome(store, cfg, job=claimed, outcome=JobOutcome("succeeded", summary="ok", result={}), now_dt=at)


def test_owner_approved_external_step_runs_with_grant_but_never_automatically(store):
    cfg = config()
    now = "2026-10-19T10:00:00Z"
    store.create_task(task_id="t1", kind="work_item", title="Apuntar DNS", summary="CNAME pedido", entities={}, expectations=[], checklist=[], now=now)
    store.create_task_proposal(
        proposal_id="p1", task_id="t1", title="Autorizar la creación del CNAME", reason_text="no existe", action_class="external", operation_id=None,
        params={}, options=[{"id": "autorizar_cambio", "label": "Sí, crea el CNAME"}, {"id": "no_autorizar", "label": "No"}],
        urgency="normal", expires_at="2026-10-22T10:00:00Z", fingerprint="fp", now=now,
    )
    assert job_block_reason(store, cfg, proposal=store.get_proposal("p1"), now_dt=NOW, auto=True) == "external_auto"
    assert enqueue_job_for_proposal(store, cfg, proposal=store.get_proposal("p1"), option="autorizar_cambio", now_dt=NOW, auto=True) is None
    assert store.list_jobs() == []
    store.respond_proposal("p1", decision="accepted", response={"option": "autorizar_cambio", "actor": "telegram:7", "channel": "telegram"}, now=now)
    job = enqueue_job_for_proposal(store, cfg, proposal=store.get_proposal("p1"), option="autorizar_cambio", now_dt=NOW)
    assert job is not None and job["action_class"] == "external"
    assert "OWNER APPROVAL" in job["prompt"] and "«Sí, crea el CNAME»" in job["prompt"] and "exactly one external action" in job["prompt"]
    assert store.get_proposal("p1")["status"] == "executing"


def test_automatic_jobs_respect_cap_cooldown_and_budget_but_owner_bypasses_the_cap(store):
    from datetime import timedelta

    cfg = config(jobs={"max_auto_per_task": 2, "auto_cooldown_minutes": 15}, limits={"jobs_per_day": 3})
    now = "2026-10-19T10:00:00Z"
    store.create_task(task_id="t1", kind="work_item", title="Bug", summary="", entities={}, expectations=[], checklist=[], now=now)
    for index in range(1, 5):
        store.create_task_proposal(proposal_id=f"p{index}", task_id="t1", title=f"Paso {index}", reason_text="", action_class="read", operation_id="investigate",
                                   params={}, options=[], urgency="normal", expires_at="2026-10-22T10:00:00Z", fingerprint=f"fp{index}", now=now)

    def accept(pid):
        store.respond_proposal(pid, decision="accepted", response={"option": "do"}, now=now)
        return store.get_proposal(pid)

    reason = lambda pid, at, auto: job_block_reason(store, cfg, proposal=store.get_proposal(pid), now_dt=at, auto=auto)  # noqa: E731
    assert enqueue_job_for_proposal(store, cfg, proposal=accept("p1"), option="do", now_dt=NOW, auto=True)
    assert reason("p2", NOW, True) == "active_job"
    _finish(store, cfg, NOW)
    assert reason("p2", NOW + timedelta(minutes=5), True) == "cooldown"
    assert reason("p2", NOW + timedelta(minutes=16), True) is None
    assert enqueue_job_for_proposal(store, cfg, proposal=accept("p2"), option="do", now_dt=NOW + timedelta(minutes=16), auto=True)
    _finish(store, cfg, NOW + timedelta(minutes=16))
    assert reason("p3", NOW + timedelta(minutes=40), True) == "task_cap"
    assert reason("p3", NOW + timedelta(minutes=40), False) is None  # the owner's approval is not capped
    assert enqueue_job_for_proposal(store, cfg, proposal=accept("p3"), option="do", now_dt=NOW + timedelta(minutes=40))
    _finish(store, cfg, NOW + timedelta(minutes=40))
    assert reason("p4", NOW + timedelta(minutes=60), False) == "budget"


def test_job_cancelled_by_a_restart_requeues_its_step_instead_of_failing(store):
    cfg = config()
    now = "2026-10-19T10:00:00Z"
    store.create_task(task_id="t1", kind="work_item", title="Bug", summary="", entities={}, expectations=[], checklist=[], now=now)
    store.create_task_proposal(proposal_id="p1", task_id="t1", title="Investigar", reason_text="", action_class="read", operation_id="investigate",
                               params={}, options=[], urgency="normal", expires_at="2026-10-22T10:00:00Z", fingerprint="fp", now=now)
    store.respond_proposal("p1", decision="accepted", response={"option": "do", "auto": True}, now=now)
    assert enqueue_job_for_proposal(store, cfg, proposal=store.get_proposal("p1"), option="do", now_dt=NOW, auto=True)
    claimed = store.claim_queued_jobs(now, "2026-10-19T10:10:00Z", 1)[0]
    assert record_job_outcome(store, cfg, job=claimed, outcome=JobOutcome("cancelled", error="runtime stopped"), now_dt=NOW) is False
    proposal = store.get_proposal("p1")
    assert proposal["status"] == "waiting" and proposal["params"]["wait_reason"] == "interrupted"
    assert store.get_job(claimed["id"])["status"] == "cancelled" and store.list_signals(kind="job_result") == []


def test_autonomous_runs_listed_externals_unattended_but_never_email(store):
    cfg = config(trust={"level": "autonomous", "overrides": {}, "auto_external": ["gmail.reply", "github.comment"]})
    now = "2026-10-19T10:00:00Z"
    store.create_task(task_id="t1", kind="work_item", title="Bug", summary="", entities={}, expectations=[], checklist=[], now=now)
    for pid, operation in (("reply", "gmail.reply"), ("deploy", "deploy.run"), ("comment", "github.comment")):
        store.create_task_proposal(proposal_id=pid, task_id="t1", title=f"Paso {pid}", reason_text="", action_class="external", operation_id=operation,
                                   params={}, options=[], urgency="normal", expires_at="2026-10-22T10:00:00Z", fingerprint=pid, now=now)
    reason = lambda pid, nat=True: job_block_reason(store, cfg, proposal=store.get_proposal(pid), now_dt=NOW, auto=True, is_native=nat)  # noqa: E731
    assert reason("reply") == "external_auto"  # email never runs unattended, even listed in auto_external
    assert reason("deploy") == "external_auto"  # never unattended
    assert reason("comment") is None  # a listed non-email external still runs unattended
    # And email with no native handler (a draft) can never fall back to a free-form agent that could send:
    store.create_task_proposal(proposal_id="draft", task_id="t1", title="Borrador", reason_text="", action_class="external", operation_id="gmail.create_draft",
                               params={}, options=[], urgency="normal", expires_at="2026-10-22T10:00:00Z", fingerprint="draft", now=now)
    assert job_block_reason(store, cfg, proposal=store.get_proposal("draft"), now_dt=NOW, auto=False, is_native=False) == "no_safe_executor"


def test_final_json_survives_fences_and_stripped_braces():
    body = '"summary": "Hecho", "findings": [], "refs": ["Draft ID: r123"], "proposed_reply": "Hi Hans", "next_steps": [], "confidence": 0.9, "effects": ["draft"]'
    assert extract_final_json(body)["refs"] == ["Draft ID: r123"]  # host stripped the outer braces
    assert extract_final_json("texto previo\n```json\n{" + body + "}\n```")["proposed_reply"] == "Hi Hans"
    assert extract_final_json("nada que parsear") is None


def test_a_job_is_told_only_the_step_the_owner_read_never_a_mail_to_send():
    """2026-11-19: the owner pressed «Hacer copia y actualizar» on a web.act step. A reply a read step had drafted
    rode on its params, so the job's prompt said APPROVED DRAFT, send it; the firewall refused the send and the step
    the owner had approved was never tried."""
    from radar.jobs.prompts import build_job_prompt

    draft = "Hola: hoy hemos recibido un aviso. ¿Hacemos copia completa?"
    task = {"kind": "check", "title": "Vulnerabilidad en un plugin", "summary": "", "checklist": [], "entities": {"url": "https://site.example/wp-admin", "draft": {"text": draft, "ref": ""}}}
    proposal = {"title": "Hacer copia completa y actualizar plugins", "reason_text": "", "operation_id": "web.act",
                "params": {"draft": draft, "draft_ref": "Draft ID: r123"},  # a row written before the fix
                "options": [{"id": "hacer_copia_actualizar", "label": "Hacer copia y actualizar"}]}
    grant = {"option": "hacer_copia_actualizar", "label": "Hacer copia y actualizar", "at": "2026-11-19T12:00:03Z", "actor": "telegram:7", "channel": "telegram"}
    for action_class in ("external", "read", "local"):
        prompt = build_job_prompt(task=task, proposal=proposal, option="hacer_copia_actualizar", action_class=action_class, signals=[], facts=[],
                                  owner={"language": "es"}, workdir=None, grant=grant)
        assert "APPROVED" not in prompt.replace("OWNER APPROVAL", "") and draft not in prompt and "r123" not in prompt
        assert "send it" not in prompt and "send that draft" not in prompt and "https://site.example/wp-admin" in prompt
    external = build_job_prompt(task=task, proposal=proposal, option="hacer_copia_actualizar", action_class="external", signals=[], facts=[],
                                owner={"language": "es"}, workdir=None, grant=grant)
    assert "exactly as its title above states it" in external and "no mail, no message" in external and "do nothing in its place" in external
    # A step that does send a text (a comment whose consent could not be bound natively) carries it, once approved.
    comment = {**proposal, "title": "Comentar en el PR", "operation_id": "github.comment"}
    assert f"<<<\n{draft}\n>>>" in build_job_prompt(task=task, proposal=comment, option="do", action_class="external", signals=[], facts=[],
                                                     owner={"language": "es"}, workdir=None, grant=grant)
    assert draft not in build_job_prompt(task=task, proposal=comment, option="do", action_class="external", signals=[], facts=[],
                                         owner={"language": "es"}, workdir=None, grant=None)


def test_a_step_that_ran_but_did_not_do_its_work_is_filed_as_failed_and_the_planner_is_told(store):
    """2026-11-19: the job behind «Hacer copia completa y actualizar plugins» was refused the one thing it tried, said so
    in its summary and anomaly, and was filed as succeeded: the notice spoke of «envío manual pendiente» and the next
    plan asked again for the approval the owner had already given."""
    from radar.jobs.service import step_status
    from radar.pipeline.process import _synthetic_extract_from_job, fell_short
    from radar.prompts import PLAN_PROMPT, RESULT_FORMAT

    assert step_status("succeeded", action_class="external", anomaly="", effects=[]) == "failed"  # nothing changed: not done
    assert step_status("succeeded", action_class="external", anomaly="", effects=["plugin updated"]) == "succeeded"
    assert step_status("succeeded", action_class="read", anomaly="login wall", effects=[]) == "failed"
    assert step_status("succeeded", action_class="read", anomaly="", effects=[]) == "succeeded"
    assert step_status("unknown", action_class="external", anomaly="exit 1", effects=[]) == "unknown"  # may have acted: stays uncertain
    cfg = config()
    claimed = _running_step(store, cfg)
    result = {"summary": "No se completó el paso: el acceso a wp-admin pide credenciales.", "findings": ["alerta confirmada"], "effects": [],
              "anomaly": "login wall: wp-admin requiere autenticación"}
    signal = record_job_outcome(store, cfg, job=claimed, outcome=JobOutcome("succeeded", summary=result["summary"], result=result), now_dt=NOW)
    assert store.get_proposal("p1")["status"] == "failed"
    [stored] = [s for s in store.list_signals(limit=10) if s["kind"] == "job_result"]
    assert stored["meta"]["status"] == "failed" and stored["title"] == "[failed] Investigar" and fell_short(stored) and signal
    job = _synthetic_extract_from_job(stored, store.get_task("t1"))["job"]
    assert job["fell_short"] is True and job["step"] == "Investigar" and job["anomaly"].startswith("login wall") and job["findings"] == ["alerta confirmada"]
    flat = " ".join(PLAN_PROMPT.split())
    for phrase in ("bundle.job.fell_short is true the step was NOT done", "An approval the owner already gave stays given",
                   "Every step does only what its title says"):
        assert phrase in flat, phrase
    assert "never a reply to an automated sender" in " ".join(RESULT_FORMAT.split())


def _running_step(store, cfg, now="2026-10-19T10:00:00Z", lease="2026-10-19T10:07:00Z", auto=True):
    try:
        store.get_task("t1")
    except KeyError:
        store.create_task(task_id="t1", kind="work_item", title="Bug", summary="", entities={}, expectations=[], checklist=[], now=now)
        store.create_task_proposal(proposal_id="p1", task_id="t1", title="Investigar", reason_text="", action_class="read", operation_id="investigate",
                                   params={}, options=[], urgency="normal", expires_at="2026-10-22T10:00:00Z", fingerprint="fp", now=now)
        store.respond_proposal("p1", decision="accepted", response={"option": "do", "auto": True}, now=now)
    assert enqueue_job_for_proposal(store, cfg, proposal=store.get_proposal("p1"), option="do", now_dt=NOW, auto=auto)
    return store.claim_queued_jobs(now, lease, 1)[0]


def _scheduler(store, cfg, at, alive=()):
    runtime = SimpleNamespace(job_tasks=[SimpleNamespace(get_name=lambda job_id=job_id: f"radar:job:{job_id}") for job_id in alive],
                              spawn_job=lambda job: None)
    return Scheduler(store, cfg, worker_id="w", clock=lambda: at, runtime=runtime)


def test_a_job_whose_lease_runs_out_keeps_it_while_it_runs_and_is_retried_once_when_lost(store):
    cfg = config()
    job = _running_step(store, cfg)
    later = NOW + timedelta(minutes=10)
    asyncio.run(_scheduler(store, cfg, later, alive=[job["id"]])._run_jobs(later))
    assert store.get_job(job["id"])["status"] == "running" and store.get_job(job["id"])["lease_until"] > "2026-10-19T10:10:00Z"
    # The gateway died under it: nobody runs it any more. Its step waits to start again, without a result signal.
    much_later = NOW + timedelta(hours=1)
    assert asyncio.run(_scheduler(store, cfg, much_later)._run_jobs(much_later))["recovered"] == 1
    assert store.get_job(job["id"])["status"] == "cancelled" and store.get_job(job["id"])["error"] == "lease expired"
    assert store.get_proposal("p1")["status"] == "waiting" and store.list_signals(kind="job_result") == []
    # Lost a second time: the step ends unknown and the task re-plans from the result signal.
    store.set_proposal_status("p1", "accepted", "2026-10-19T11:00:00Z")
    again = _running_step(store, cfg, now="2026-10-19T11:00:00Z", lease="2026-10-19T11:07:00Z", auto=False)  # past the auto cooldown
    end = NOW + timedelta(hours=2)
    asyncio.run(_scheduler(store, cfg, end)._run_jobs(end))
    assert store.get_job(again["id"])["status"] == "unknown" and store.get_proposal("p1")["status"] == "unknown"
    assert [s["meta"]["status"] for s in store.list_signals(kind="job_result")] == ["unknown"]


def test_a_step_left_executing_by_a_lost_job_is_released(store):
    cfg = config()
    job = _running_step(store, cfg)
    # Before 2026-10-25 the lost job was closed and its step forgotten, executing for good.
    store.finish_job(job["id"], fencing_token=job["fencing_token"], status="unknown", summary=None, result={}, usage={}, error="lease expired",
                     now="2026-10-19T10:08:00Z")
    assert store.get_proposal("p1")["status"] == "executing"
    assert release_orphans(store, cfg, NOW + timedelta(days=2)) == 1
    proposal = store.get_proposal("p1")
    assert proposal["status"] == "waiting" and proposal["params"]["wait_reason"] == "interrupted"
    assert release_orphans(store, cfg, NOW + timedelta(days=2)) == 0


def test_a_step_cut_short_is_named_and_told_to_the_owner_who_approved_it(store):
    from conftest import active_config, verify_destination
    from radar.delivery.dispatch import notify_job_result
    from radar.pipeline.process import fell_short

    # The child says what cut it short; the runner keeps it beside the exit code.
    async def out_of_turns(argv, stdin, timeout):
        final = {"summary": "I could not finish the cancellation.", "findings": ["booking found"], "refs": [], "proposed_reply": "", "next_steps": ["press Verify"],
                 "confidence": 0.6, "effects": [], "anomaly": "out of turns"}
        return 1, json.dumps({"type": "result", "text": json.dumps(final), "session_id": "s", "exit_code": 1}), ""

    outcome = asyncio.run(JobRunner(spawn=out_of_turns, max_seconds=10).run({"id": "j", "prompt": "Cancel", "workdir": None}))
    assert outcome.status == "failed" and outcome.result["anomaly"] == "out of turns (exit 1)" and outcome.error == "out of turns (exit 1)"
    assert outcome.summary == "I could not finish the cancellation." and outcome.result["findings"] == ["booking found"]  # what it learnt still counts
    external = asyncio.run(JobRunner(spawn=out_of_turns, max_seconds=10).run({"id": "j", "prompt": "Cancel", "workdir": None, "action_class": "external"}))
    assert external.status == "unknown"  # it may have clicked before it ran out
    # What counts as falling short: a failure, an anomaly, or an external step with nothing done.
    assert fell_short({"meta": {"status": "failed"}}) and fell_short({"meta": {"status": "succeeded", "anomaly": "out of turns"}})
    assert fell_short({"meta": {"status": "succeeded", "action_class": "external", "effects": []}})
    assert not fell_short({"meta": {"status": "succeeded", "action_class": "external", "effects": ["booking 123 cancelled"]}})
    assert not fell_short({"meta": {"status": "succeeded", "action_class": "read", "effects": []}})
    # The notice says the approved step could not be completed, urgently, even though the job "succeeded".
    cfg = active_config()
    verify_destination(store)
    now = "2026-10-19T10:00:00Z"
    store.create_task(task_id="t9", kind="trip", title="Viaje Berlín", summary="", entities={}, expectations=[], checklist=[], now=now)
    store.create_task_proposal(proposal_id="p9", task_id="t9", title="Cancelar hotel CENTRAL 4-5 dic", reason_text="", action_class="external", operation_id="web.act",
                               params={}, options=[{"id": "cancelar_hotel", "label": "Cancelar el hotel"}], urgency="normal", expires_at="2026-10-22T10:00:00Z", fingerprint="fp9", now=now)
    signal = {"id": "sig9", "kind": "job_result", "title": "[succeeded] Cancelar hotel CENTRAL 4-5 dic", "snippet": "I could not finish the cancellation.",
              "meta": {"status": "succeeded", "proposal_id": "p9", "job_id": "j9", "action_class": "external", "effects": [], "anomaly": "out of turns (exit 1)", "findings": ["booking found"]}}
    assert notify_job_result(store, cfg, task_id="t9", signal=signal, now_dt=NOW)
    [row] = [r for r in store.list_outbox(limit=10) if r.get("task_id") == "t9"]
    text = json.dumps(row["payload"], ensure_ascii=False)
    assert "No se pudo completar el paso que autorizaste" in text and "out of turns" in text and row["payload"]["urgent"] is True


@pytest.mark.parametrize("broker_status", ["expired", "completed", "uncertain"])
def test_browser_review_tracks_outcome_and_reoffers_only_confirmed_expiry(store, broker_status):
    from conftest import active_config, verify_destination
    from radar.jobs.mail_review import check_due_reviews
    from radar.sources.base import iso

    cfg = active_config(owner={"language": "en", "timezone": "America/New_York"})
    verify_destination(store)
    now, deadline = iso(NOW), iso(NOW + timedelta(minutes=15))
    store.create_task(task_id="reply-review", kind="work_item", title="Reply to colleague", summary="",
                      entities={}, expectations=[], checklist=[], now=now)
    options = [{"id": "send", "label": "Send"}, {"id": "no", "label": "No"}]
    store.create_task_proposal(proposal_id="first", task_id="reply-review", title="Send reply", reason_text="",
                               action_class="external", operation_id="gmail.reply", params={}, options=options,
                               urgency="normal", expires_at=deadline, fingerprint="reply-review", now=now, status="executing")
    params = {"account": "me@example.test", "message_id": "ab12", "body": "See you Tuesday."}
    store.create_job(job_id="review-job", task_id="reply-review", proposal_id="first", kind="native",
                     prompt=json.dumps({"params": params}), action_class="external", now=now)
    [job] = store.claim_queued_jobs(now, deadline, limit=1)
    action_id = "a" * 64
    link = "https://review.example.test/" + action_id
    result = {"operation": "gmail.reply", "approval_pending": True, "refs": [link],
              "review_action_id": action_id, "review_expires_at": deadline}
    assert record_job_outcome(store, cfg, job=job, outcome=JobOutcome("unknown", result=result), now_dt=NOW)
    [row] = [r for r in store.list_outbox(limit=10) if r.get("task_id") == "reply-review"]
    assert "No email has been sent" in row["payload"]["text"]
    assert link in row["payload"]["text"] and row["payload"]["urgent"] is True
    assert store.get_job("review-job")["status"] == store.get_proposal("first")["status"] == "unknown"
    assert store.get_task("reply-review")["status"] == "needs_user"
    assert store.list_signals() == []

    checks = []

    def check(ident):
        checks.append(ident)
        return broker_status

    rt = SimpleNamespace(store=store, config=cfg, write_provider=lambda *_a, **_k: SimpleNamespace(reply_review_status=check))
    assert check_due_reviews(rt, NOW) == 0 and checks == []
    after = NOW + timedelta(minutes=16)
    assert check_due_reviews(rt, after) == 1 and checks == [action_id]
    assert check_due_reviews(rt, after) == 0
    assert store.get_job("review-job")["result"]["review_status"] == broker_status
    if broker_status == "expired":
        [retry] = store.list_proposals(task_id="reply-review", statuses=("pending",))
        assert retry["params"] == {"ask": True, "draft": params["body"], "native": params}
    else:
        assert store.list_proposals(task_id="reply-review", statuses=("pending",)) == []
    assert len(store.list_jobs(task_id="reply-review")) == 1  # a fresh proposal never starts a job by itself


def test_a_finished_jobs_session_is_archived_through_the_host_and_never_blocks_the_outcome():
    from radar.jobs.service import archive_job_session

    archived: list[str] = []
    assert archive_job_session("local-abc", archiver=lambda sid: archived.append(sid) or True) is True and archived == ["local-abc"]
    assert archive_job_session("", archiver=lambda sid: True) is False and archive_job_session(None, archiver=lambda sid: True) is False
    assert archive_job_session("local-x", archiver=lambda sid: (_ for _ in ()).throw(RuntimeError("no host"))) is False
    assert archive_job_session("local-y", archiver=lambda sid: False) is False
    # Without the host package the default archiver cannot import it: nothing happens, nothing raises.
    assert archive_job_session("local-z") is False


def test_the_result_of_an_approved_step_is_told_in_the_planners_prose_not_as_a_block(store):
    """2026-11-11: «cancel the subscription» hit a login wall and came back as a block (the receipt quoted again, the
    checklist, five findings with an internal key), without the one thing the planner had written: what it does next."""
    from conftest import active_config, verify_destination
    from radar.delivery.dispatch import notify_job_result

    cfg = active_config()
    verify_destination(store)
    now = "2026-10-19T10:00:00Z"
    store.create_task(task_id="t10", kind="purchase", title="Recibo Starter", summary="", entities={}, expectations=[],
                      checklist=[{"item": "Revisar renovación", "status": "missing", "note": ""}], now=now)
    store.create_task_proposal(proposal_id="p10", task_id="t10", title="Cancelar Starter antes del 11 dic", reason_text="", action_class="external", operation_id="web.act",
                               params={}, options=[{"id": "cancelar", "label": "Cancelar"}], urgency="normal", expires_at="2026-10-22T10:00:00Z", fingerprint="fp10", now=now)
    signal = {"id": "sig10", "kind": "job_result", "title": "[succeeded] Cancelar Starter antes del 11 dic", "snippet": "No se completó la cancelación.",
              "meta": {"status": "succeeded", "proposal_id": "p10", "job_id": "j10", "action_class": "external", "effects": [], "anomaly": "login wall",
                       "findings": ["La decisión registrada starter_renovacion=cancelar sigue pendiente"]}}
    said = "No pude cancelar el Starter: el acceso falló y no hay credencial guardada.\nReintentaré con el código por correo."
    assert notify_job_result(store, cfg, task_id="t10", signal=signal, now_dt=NOW, message=said)
    [row] = [r for r in store.list_outbox(limit=10) if r.get("task_id") == "t10"]
    text = row["payload"]["text"]
    # It opens with the step that did not happen, by its name, whatever the prose goes on to say.
    assert text == "⚠️ No he podido hacer «Cancelar Starter antes del 11 dic». No pude cancelar el Starter: el acceso falló y no hay credencial guardada. Reintentaré con el código por correo."
    assert row["payload"]["urgent"] is True and row["payload"]["exempt"] is True and row["payload"]["buttons"]  # still urgent, still answerable
    # A step that did its work carries no warning mark.
    done = {**signal, "id": "sig11", "meta": {**signal["meta"], "job_id": "j11", "anomaly": "", "effects": ["suscripción cancelada"]}}
    assert notify_job_result(store, cfg, task_id="t10", signal=done, now_dt=NOW, message="Cancelado. El plan sigue activo hasta el 11 de diciembre.")
    texts = [r["payload"]["text"] for r in store.list_outbox(limit=10) if r.get("task_id") == "t10"]
    assert "Cancelado. El plan sigue activo hasta el 11 de diciembre." in texts


def test_every_finished_jobs_session_is_archived_once_whatever_way_the_job_ended(store):
    """2026-12-11: new jobs were archived at their end, but a job that timed out or was cancelled was not, and the 199
    sessions left behind while the host call was broken (2026-11-23 to 2026-12-09) were still in the owner's lists."""
    import asyncio
    from datetime import timedelta
    from types import SimpleNamespace

    from radar.jobs.runner import JobOutcome
    from radar.jobs.service import (archive_sessions, enqueue_job_for_proposal, job_sessions_swept, job_sessions_to_sweep, record_job_outcome)
    from radar.scheduler import Scheduler
    from radar.transports import TransportRegistry
    import radar.jobs.service as service
    from conftest import active_config

    cfg = active_config()
    now = "2026-10-19T10:00:00Z"
    store.create_task(task_id="t1", kind="work_item", title="Tarea", summary="", entities={}, expectations=[], checklist=[], now=now)
    ends = [("succeeded", "s-ok"), ("timed_out", "s-timeout"), ("failed", "s-failed"), ("succeeded", "")]
    for index, (status, session) in enumerate(ends):
        store.create_task_proposal(proposal_id=f"p{index}", task_id="t1", title=f"Paso {index}", reason_text="", action_class="read", operation_id="investigate",
                                   params={}, options=[], urgency="normal", expires_at="2026-10-22T10:00:00Z", fingerprint=f"p{index}", now=now)
        store.respond_proposal(f"p{index}", decision="accepted", response={"option": "do", "actor": "telegram:7", "channel": "telegram"}, now=now)
        at = NOW + timedelta(minutes=20 * index)
        assert enqueue_job_for_proposal(store, cfg, proposal=store.get_proposal(f"p{index}"), option="do", now_dt=at)
        job = store.claim_queued_jobs(at.isoformat().replace("+00:00", "Z"), (at + timedelta(minutes=10)).isoformat().replace("+00:00", "Z"), 2)[0]
        if session:
            store.bind_job_session(job["id"], session, now=now)  # learnt from the gateway while the job ran
        record_job_outcome(store, cfg, job=job, outcome=JobOutcome(status, summary="x", error="" if status == "succeeded" else status), now_dt=at)
    later = NOW + timedelta(hours=3)
    due = job_sessions_to_sweep(store, cfg, later)
    assert [ref for _, ref in due] == ["s-ok", "s-timeout", "s-failed"]  # every way a job ends; a job with no session has none
    archived: list[str] = []
    assert archive_sessions([ref for _, ref in due], archiver=lambda ref: archived.append(ref) or True) == 3
    job_sessions_swept(store, due[-1][0], later)
    assert job_sessions_to_sweep(store, cfg, later) == []  # each once: a session the owner brings back is left alone
    assert job_sessions_to_sweep(store, {**cfg, "jobs": {**cfg.get("jobs", {}), "archive_sessions": False}}, later) == []
    # The tick does it, and a host that cannot be reached leaves the sweep where it was.
    store.update_source_cursor(service.JOBS_SOURCE_ID, {}, now)
    scheduler = Scheduler(store, cfg, worker_id="w", transports=TransportRegistry(), clock=lambda: later, runtime=SimpleNamespace(paused=False, gate=None, job_tasks=set()))
    calls: list[str] = []

    def down(ref):
        raise RuntimeError("store locked")

    service_archiver = service.host_archive_session
    try:
        service.host_archive_session = down
        assert asyncio.run(scheduler._sweep_job_sessions(later)) == 0 and len(job_sessions_to_sweep(store, cfg, later)) == 3
        service.host_archive_session = lambda ref: calls.append(ref) or True
        assert asyncio.run(scheduler._sweep_job_sessions(later)) == 3 and calls == ["s-ok", "s-timeout", "s-failed"]
        assert asyncio.run(scheduler._sweep_job_sessions(later)) == 0
    finally:
        service.host_archive_session = service_archiver
