"""What the owner said is planned first and outside the tick; the rest of the queue is worked on a few at a time."""
from __future__ import annotations

import asyncio
from datetime import timedelta
from types import SimpleNamespace

from conftest import NOW, active_config

from radar.scheduler import PARALLEL_BUNDLES, Scheduler
from radar.transports import TransportRegistry


def _iso(value):
    return value.isoformat().replace("+00:00", "Z")


def _signals(store, *, mail=4, answer_for="t1"):
    now = _iso(NOW)
    store.add_source(source_id="src", kind="gmail", account_ref="a", resource_scope={}, retention_days=30, now=now)
    for index in range(mail):  # older mail, each its own thread
        store.add_signal(signal_id=f"m{index}", source_id="src", kind="email", occurred_at=now, external_ref=f"m{index}", group_key=f"thread:{index}",
                         title="Correo", snippet="", meta={}, fingerprint=f"m{index}", now=now)
    later = _iso(NOW + timedelta(minutes=3))
    store.add_signal(signal_id="a1", source_id=store.ensure_owner_source(later), kind="user_reply", occurred_at=later, external_ref="answer:p1",
                     group_key=f"task:{answer_for}", title="¿Retomamos? → no", snippet="", meta={"task_id": answer_for}, fingerprint="a1", now=later)


def test_what_the_owner_said_is_claimed_before_older_mail(store):
    _signals(store)
    at, lease = _iso(NOW + timedelta(minutes=5)), _iso(NOW + timedelta(minutes=15))
    only = store.claim_signal_bundles(at, lease, 5, owner_only=True)
    assert [b["group_key"] for b in only] == ["task:t1"]
    store.defer_signals(only[0]["signals"], next_attempt_at=at, error="again", now=at, counts_attempt=False)
    assert store.claim_signal_bundles(at, lease, 2)[0]["group_key"] == "task:t1"  # the newest, and still the first


def test_one_tasks_answer_can_be_claimed_alone(store):
    _signals(store)
    at, lease = _iso(NOW + timedelta(minutes=5)), _iso(NOW + timedelta(minutes=15))
    assert [b["group_key"] for b in store.claim_signal_bundles(at, lease, 5, group_key="task:t1")] == ["task:t1"]
    assert store.claim_signal_bundles(at, lease, 5, group_key="task:t1") == []  # leased: the tick will not take it twice
    assert len(store.claim_signal_bundles(at, lease, 10)) == 4


def test_the_queue_is_worked_on_a_few_bundles_at_a_time_and_an_answer_outside_the_tick(store, monkeypatch):
    import radar.pipeline.process as process

    _signals(store, mail=6)
    running = peak = 0
    seen: list[str] = []

    async def fake_bundle(rt, bundle, now_dt):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.02)
        running -= 1
        seen.append(bundle["group_key"])
        store.finish_signals(bundle["signals"], status="ignored", reason="test", now=_iso(now_dt))
        return {"group": bundle["group_key"]}

    monkeypatch.setattr(process, "process_bundle", fake_bundle)
    cfg = active_config()
    at = NOW + timedelta(minutes=5)
    scheduler = Scheduler(store, cfg, worker_id="w", transports=TransportRegistry(), clock=lambda: at, runtime=SimpleNamespace(paused=False, gate=None))
    # The owner's answer is planned now, alone, without the mail that was there before it.
    assert [o["group"] for o in asyncio.run(scheduler.answer_now("t1"))] == ["task:t1"]
    assert seen == ["task:t1"]
    assert asyncio.run(scheduler.answer_now("t1")) == []  # nothing left of it for the tick
    outcomes = asyncio.run(scheduler._process_signals(at))
    assert len(outcomes) == 5 and 1 < peak <= PARALLEL_BUNDLES


def test_an_answer_launches_its_plan_and_a_snooze_does_not():
    from radar.delivery.telegram_ui import plan_from_answer

    launched: list[str] = []

    class FakeScheduler:
        async def answer_now(self, task_id):
            launched.append(task_id)
            return []

    rt = SimpleNamespace(scheduler=FakeScheduler(), loop=None)

    async def scenario():
        assert plan_from_answer(rt, {"outcome": "own_answer", "proposal": {"task_id": "t1"}}) is True
        assert plan_from_answer(rt, {"outcome": "noted"}, {"task_id": "t2", "payload": {}}) is True
        assert plan_from_answer(rt, {"outcome": "snoozed", "proposal": {"task_id": "t3"}}) is False
        assert plan_from_answer(rt, {"outcome": "answered", "proposal": {}}) is False
        await asyncio.sleep(0)

    asyncio.run(scenario())
    assert launched == ["t1", "t2"]
