"""An approval names the connector tool it lets a step use, and a step refused for want of one says so with a way out."""
from __future__ import annotations

from datetime import timedelta

from conftest import NOW, active_config, plan_answer, verify_destination

from radar.delivery.notice import proposal_buttons
from radar.delivery.responses import respond_to_proposal
from radar.jobs.firewall import allowed_tools_for_step, block_message, grantable, guard_tool_call, tool_label
from radar.jobs.mark import parse_mark
from radar.jobs.runner import JobOutcome
from radar.jobs.service import enqueue_job_for_proposal, record_job_outcome
from radar.pipeline import act, reason
from radar.pipeline.reconcile import reconcile

TOOL = "mcp__cloudflare_naroh__execute"


def _iso(value):
    return value.isoformat().replace("+00:00", "Z")


def _approved_step_refused_its_tool(store, cfg):
    """The owner approves «recreate the DNS record»; the step's operation opens no tool and the connector is refused."""
    now = _iso(NOW)
    store.create_task(task_id="t1", kind="work_item", title="Migración DNS", summary="", entities={}, expectations=[], checklist=[], now=now)
    store.create_task_proposal(proposal_id="p1", task_id="t1", title="Recrear el registro A de transcripciones", reason_text="", action_class="external",
                               operation_id="web.act", params={}, options=[{"id": "recrear", "label": "Recrear ahora"}, {"id": "no", "label": "No recrear"}],
                               urgency="normal", expires_at=_iso(NOW + timedelta(days=3)), fingerprint="p1", now=now, batch_key="now")
    assert respond_to_proposal(store, cfg, proposal_id="p1", option="recrear", actor="telegram:7", now_dt=NOW)["outcome"] == "accepted"
    assert enqueue_job_for_proposal(store, cfg, proposal=store.get_proposal("p1"), option="recrear", now_dt=NOW)
    job = store.claim_queued_jobs(now, _iso(NOW + timedelta(minutes=10)), 2)[0]
    mark = parse_mark(job["prompt"])
    refusal = guard_tool_call(TOOL, {"code": "create record"}, job=mark)
    assert refusal and refusal["message"] == block_message(TOOL, "external") and grantable(TOOL, mark, refusal)
    store.note_blocked_tool(job["id"], TOOL, now)  # what the pre_tool_call hook does as it refuses
    store.note_blocked_tool(job["id"], TOOL, now)
    record_job_outcome(store, cfg, job=job, outcome=JobOutcome("succeeded", summary="No se recreó el registro.", result={"anomaly": "radar refused the connector"}), now_dt=NOW)
    return job


def test_only_a_connector_refused_for_want_of_a_grant_in_an_approved_step_can_be_offered():
    external, read = {"action_class": "external", "allow": ""}, {"action_class": "read", "allow": ""}
    assert grantable(TOOL, external, guard_tool_call(TOOL, {}, job=external))
    assert not grantable(TOOL, read, guard_tool_call(TOOL, {}, job=read))  # a step Radar chose alone is never widened
    assert not grantable("terminal", external, {"action": "block", "message": block_message("terminal", "external")})  # not a connector
    assert not grantable(TOOL, external, {"action": "block", "message": "radar refused: secrets are not read from a job"})  # another rule refused it
    assert not grantable(TOOL, external, None) and tool_label(TOOL) == "cloudflare_naroh"


def test_a_step_refused_its_tool_tells_the_owner_and_offers_to_allow_it_for_that_step(store):
    cfg = active_config()
    verify_destination(store)
    job = _approved_step_refused_its_tool(store, cfg)
    # The failure reaches the owner at once, names the connector and carries the way out.
    notice = next(row for row in store.list_outbox(limit=10) if (row.get("payload") or {}).get("job_failed") == job["id"])
    text, labels = notice["payload"]["text"], [b["label"] for row in notice["payload"]["buttons"] for b in row]
    assert "No he podido hacer «Recrear el registro A de transcripciones»" in text and "cloudflare_naroh" in text
    assert "Permitir cloudflare_naroh y reintentar" in labels and "No permitir" in labels
    offer = next(p for p in store.list_proposals(statuses=("pending",), task_id="t1") if (p.get("params") or {}).get("retry_of") == "p1")
    assert offer["params"]["grant_tools"] == [TOOL] and offer["action_class"] == "external" and offer["title"] == "Recrear el registro A de transcripciones"
    signal = next(s for s in store.list_signals() if s["kind"] == "job_result")
    assert signal["meta"]["blocked_tools"] == [TOOL]
    # They allow it: the same step runs again and this time the connector is let through, and nothing else is.
    pressed = next(b for row in notice["payload"]["buttons"] for b in row if b["label"].startswith("Permitir"))
    later = NOW + timedelta(minutes=30)
    assert respond_to_proposal(store, cfg, proposal_id=offer["id"], option=pressed["data"].rsplit(":", 1)[-1], actor="telegram:7", now_dt=later)["outcome"] == "accepted"
    assert enqueue_job_for_proposal(store, cfg, proposal=store.get_proposal(offer["id"]), option="permitir", now_dt=later)
    again = next(j for j in store.list_jobs(task_id="t1") if j["proposal_id"] == offer["id"])
    mark = parse_mark(again["prompt"])
    assert TOOL in mark["allow"].split(",")
    assert guard_tool_call(TOOL, {"code": "create record"}, job=mark) is None
    assert guard_tool_call("mcp__cloudflare_naroh__delete_zone", {}, job=mark) is not None  # the grant is of that tool alone
    assert guard_tool_call("mcp__gmail__send_email", {"to": "a@example.org"}, job=mark) is not None
    # The first step's own job, and any other step, are as closed as before.
    assert allowed_tools_for_step(store.get_proposal("p1")) == ""


def test_a_replan_neither_rewrites_nor_takes_back_the_offer(store):
    cfg = active_config()
    verify_destination(store)
    _approved_step_refused_its_tool(store, cfg)
    offer = next(p for p in store.list_proposals(statuses=("pending",), task_id="t1") if (p.get("params") or {}).get("retry_of") == "p1")
    same = {"title": "Recrear el registro A de transcripciones", "rationale": "", "action_class": "external", "operation": "web.act", "when": "", "urgency": "normal",
            "options": [{"id": "recrear", "label": "Recrear ahora"}, {"id": "no", "label": "No recrear"}]}
    kept, superseded = reconcile(store, "t1", [same], _iso(NOW))
    assert kept == [] and offer["id"] not in superseded  # the planner offers the step again: the offer with the tool stands
    assert reconcile(store, "t1", [], _iso(NOW))[1] == []  # and a plan with no steps does not withdraw it
    after = store.get_proposal(offer["id"])
    assert after["status"] == "pending" and after["params"]["grant_tools"] == [TOOL]
    assert "bundle.job.blocked_tools" in " ".join(reason.PLAN_PROMPT.split())


def _catalogue(tmp_path, monkeypatch):
    """A profile with two connectors, as the host's schema cache describes them."""
    import json

    import radar.jobs.catalogue as catalogue

    (tmp_path / "cache").mkdir()
    (tmp_path / "cache" / "mcp_schema_cache.json").write_text(json.dumps({
        "cloudflare-naroh": {"tools": [{"name": "execute"}, {"name": "search"}, {"name": "whoami"}]},
        "trello": {"tools": [{"name": "list_boards"}, {"name": "move_card"}]},
    }), encoding="utf-8")
    real = catalogue.connector_tools
    monkeypatch.setattr(catalogue, "connector_tools", lambda home=None: real(tmp_path))
    return catalogue


def test_the_catalogue_knows_the_connectors_tools_and_which_change_things(tmp_path, monkeypatch):
    catalogue = _catalogue(tmp_path, monkeypatch)
    assert catalogue.known(TOOL) and not catalogue.known("mcp__cloudflare_naroh__delete_everything") and not catalogue.known("terminal")
    about = catalogue.changing_tools_for("El registro A de transcripciones en Cloudflare no existe")
    assert about == {"cloudflare_naroh": [TOOL]}  # the connector the task is about, and only what changes something
    assert catalogue.changing_tools_for("Recibo de la luz de diciembre") == {}


def test_a_plan_can_name_the_connector_in_the_approval_and_the_button_says_so(store, tmp_path, monkeypatch):
    _catalogue(tmp_path, monkeypatch)
    cfg = active_config()
    step = {"title": "Recrear el registro A", "rationale": "", "action_class": "external", "operation": "web.act", "when": "", "urgency": "normal",
            "options": [{"id": "recrear", "label": "Recrear ahora"}, {"id": "no", "label": "No recrear"}],
            "tools": [TOOL, "rm -rf /", "terminal", "MCP__Cloudflare_Naroh__Execute", "mcp__cloudflare_naroh__invented"]}
    look = {**step, "title": "Mirar la zona", "action_class": "read", "operation": "web.read"}
    plan = reason.validate_plan(plan_answer(proposals=[step, look]))
    assert plan["proposals"][0]["tools"] == [TOOL, "mcp__cloudflare_naroh__invented"] and "tools" not in plan["proposals"][1]
    result = act.apply(store, cfg, signals=[], extract=None, plan=plan, now_dt=NOW, preferences=[])
    made = next(p for p in store.list_proposals(task_id=result.task_id) if p["title"] == "Recrear el registro A")
    assert made["params"]["grant_tools"] == [TOOL]  # a name no connector has is not put in front of the owner
    assert TOOL in allowed_tools_for_step(made).split(",")
    assert proposal_buttons(made, "es")[0]["label"] == "Recrear ahora · usa cloudflare_naroh"


def test_what_a_looking_step_says_acting_will_need_is_named_in_the_first_approval(store, tmp_path, monkeypatch):
    """The owner's point, 2026-12-11: «it makes no sense for the first step to fail». The step that looks reports the
    tool the step that acts will need; the approval of that step names it, and its first run is let through."""
    _catalogue(tmp_path, monkeypatch)
    cfg = active_config()
    verify_destination(store)
    now = _iso(NOW)
    store.create_task(task_id="t1", kind="work_item", title="Migración DNS", summary="", entities={}, expectations=[], checklist=[], now=now)
    store.create_task_proposal(proposal_id="look", task_id="t1", title="Revisar la zona DNS", reason_text="", action_class="read", operation_id="investigate",
                               params={}, options=[], urgency="normal", expires_at=_iso(NOW + timedelta(days=3)), fingerprint="look", now=now)
    store.respond_proposal("look", decision="accepted", response={"auto": True, "trust": "autonomous"}, now=now)
    assert enqueue_job_for_proposal(store, cfg, proposal=store.get_proposal("look"), option="do", now_dt=NOW)
    job = store.claim_queued_jobs(now, _iso(NOW + timedelta(minutes=10)), 2)[0]
    record_job_outcome(store, cfg, job=job, now_dt=NOW, outcome=JobOutcome("succeeded", summary="Falta el registro A.", result={
        "needs_tools": [TOOL, "mcp__gmail__send_everything", "terminal"]}))
    assert store.needed_tools_for_task("t1") == [TOOL]  # only what a connector really has
    # The plan offers the step that acts and lists no tool: the approval names what the task needs all the same.
    step = {"title": "Recrear el registro A de transcripciones", "rationale": "", "action_class": "external", "operation": "web.act", "when": "", "urgency": "normal",
            "options": [{"id": "recrear", "label": "Recrear ahora"}, {"id": "no", "label": "No recrear"}]}
    plan = reason.validate_plan(plan_answer(task_match={"decision": "advances", "task_id": "t1", "why": "job"}, proposals=[step]))
    act.apply(store, cfg, signals=[], extract=None, plan=plan, now_dt=NOW + timedelta(minutes=5), preferences=[], existing_task=store.get_task("t1"))
    made = next(p for p in store.list_proposals(statuses=("pending",), task_id="t1") if p["title"].startswith("Recrear"))
    assert made["params"]["grant_tools"] == [TOOL] and proposal_buttons(made, "es")[0]["label"] == "Recrear ahora · usa cloudflare_naroh"
    at = NOW + timedelta(minutes=10)
    assert respond_to_proposal(store, cfg, proposal_id=made["id"], option="recrear", actor="telegram:7", now_dt=at)["outcome"] == "accepted"
    assert enqueue_job_for_proposal(store, cfg, proposal=store.get_proposal(made["id"]), option="recrear", now_dt=at)
    first_try = next(j for j in store.list_jobs(task_id="t1") if j["proposal_id"] == made["id"])
    assert guard_tool_call(TOOL, {"code": "create record"}, job=parse_mark(first_try["prompt"])) is None
    # A step whose operation already opens its tools (a mail reply) is not handed the task's connector on top.
    mail = {"title": "Responder a Ana", "rationale": "", "action_class": "external", "operation": "gmail.reply", "when": "", "urgency": "normal", "options": []}
    assert act._tools_to_name(store, "t1", mail) == []
    # The task's context tells the planner what was needed and what the connector offers.
    from radar.pipeline.process import task_context

    context = task_context(store, {**store.get_task("t1"), "summary": "El registro de Cloudflare no existe"})
    assert context["needed_tools"] == [TOOL] and context["connector_tools"] == {"cloudflare_naroh": [TOOL]}


def test_a_tool_a_looking_step_reached_for_is_kept_too():
    from radar.jobs.firewall import wanted

    read = {"action_class": "read", "allow": ""}
    assert wanted(TOOL, read, guard_tool_call(TOOL, {}, job=read))  # refused, and remembered for the step that acts
    assert not wanted("terminal", read, {"action": "block", "message": block_message("terminal", "read")})
    assert not wanted(TOOL, read, None)


def test_a_tool_named_in_an_earlier_result_as_refused_counts_for_tasks_older_than_the_record(store, tmp_path, monkeypatch):
    """The task of 2026-12-11 had failed twice before anything was recorded: its jobs' own accounts name the tool."""
    from radar.jobs.catalogue import task_needed_tools

    _catalogue(tmp_path, monkeypatch)
    cfg = active_config()
    now = _iso(NOW)
    store.create_task(task_id="t1", kind="work_item", title="Migración DNS", summary="", entities={}, expectations=[], checklist=[], now=now)
    store.create_task_proposal(proposal_id="p1", task_id="t1", title="Recrear el registro A", reason_text="", action_class="external", operation_id="web.act",
                               params={}, options=[{"id": "do", "label": "Recrear"}], urgency="normal", expires_at=_iso(NOW + timedelta(days=3)), fingerprint="p1", now=now)
    store.respond_proposal("p1", decision="accepted", response={"option": "do", "actor": "telegram:7", "channel": "telegram"}, now=now)
    assert enqueue_job_for_proposal(store, cfg, proposal=store.get_proposal("p1"), option="do", now_dt=NOW)
    job = store.claim_queued_jobs(now, _iso(NOW + timedelta(minutes=10)), 2)[0]
    record_job_outcome(store, cfg, job=job, now_dt=NOW, outcome=JobOutcome(
        "succeeded", summary="No se recreó.", error="radar refused mcp__cloudflare_naroh__execute por política solo-lectura del paso; también mcp__nada__inventado"))
    assert task_needed_tools(store, "t1") == [TOOL]
