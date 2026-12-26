"""Offline checks for Korean setup, notices and presentation."""
from string import Formatter

from conftest import FakeContext, NOW, config
from radar import cli, trust
from radar.delivery import context, remind
from radar.i18n import STRINGS, language_name, language_of, t
from radar.pipeline import checklists, conflicts, consolidate
from radar.render import cards
from radar.render.report import render_task_report
from radar.reversibility import build_origin_mark

ZONE = "Asia/Seoul"
# Saturday in UTC, Sunday in Seoul.
STAMP = "2026-12-26T15:30:00Z"


def test_localization_keeps_all_format_arguments():
    def fields(value):
        return sorted((name, spec, conv) for _, name, spec, conv in Formatter().parse(value) if name)
    assert STRINGS["ko"].keys() == STRINGS["en"].keys()
    for key, template in STRINGS["en"].items():
        assert fields(STRINGS["ko"][key]) == fields(template), key
    assert language_name("ko-KR") == "Korean"
    assert "확인" in t("ko-KR", "verified")
    assert "승인" in trust.guide_text("ko-KR")


def test_distinguish_new_subject_and_body_from_quoted_mail():
    assert context.clean_subject("전달: Re: 답장： 회의 일정") == "회의 일정"
    assert context.strip_quoted("취소하지 마세요. 보낸 사람: A <a@example.org> 보낸 날짜: 금요일 취소해요") == "취소하지 마세요."
    assert context.strip_quoted("현재 일정 유지. 2026년 9월 3일 오후 1시 담당자님이 작성한 메일: 변경") == "현재 일정 유지."
    assert context.when(STAMP, language="ko-KR", tz=ZONE, now_dt=NOW) == "12월 27일 00:30"


def test_localize_cards_without_rescheduling():
    assert all("ko" in row["label"] for row in cards.builtin_rows(STAMP))
    assert cards._day_label(STAMP, "ko", ZONE)["weekday"] == "일요일"
    assert cards.cron_label("0 9 * * 3", "ko") == "매주 수요일 09:00"
    assert cards.cron_label("30 10 * * 1-5", "ko") == "평일 10:30"
    assert cards.cron_label("30 10 * * 0,6", "ko") == "주말 10:30"
    assert cards.cron_label("0 9 1 * *", "ko") == "0 9 1 * *"
    assert cards.cron_label("0 9 * * *", "ko") == "매일 09:00"
    assert "일정" in cards._words("회의 일정")
    assert remind.describe_schedule("0 9 * * 0", "ko-KR") == "매주 일요일 09:00"
    assert checklists.label("order confirmed", "ko_KR") == "주문 확인"
    assert language_of("KO_kr") == "ko" and language_of("es") == "es"
    assert language_of("zh") == "en"


def test_report_date_status_and_escaping():
    page = render_task_report({"id": "t", "kind": "commitment", "status": "waiting", "title": "<script>예시</script>",
                               "due_at": STAMP}, facts=[{"key": "role", "value": "테스트"}],
                              signals=[{"kind": "email", "occurred_at": STAMP}], proposals=[{"status": "pending"}],
                              jobs=[{"status": "succeeded"}], language="ko-KR", tz=ZONE)
    for fragment in ["lang='ko'", "응답 대기", "약속", "2026년 12월 27일 00:30 KST", "실행 기록", "성공", "메일", "확인된 사실"]:
        assert fragment in page
    assert "<script>" not in page and "&lt;script&gt;" in page
    assert "검토" in build_origin_mark("t", ["f1"], "ko")
    assert "근거가 없습니다" in build_origin_mark("t", [], "ko")


def test_korean_setup_preserves_defaults(monkeypatch, tmp_path, capsys):
    ctx = FakeContext(config(owner={"language": "ko", "timezone": ZONE}))
    monkeypatch.setattr(cli, "_hermes_home", lambda: tmp_path)
    monkeypatch.setattr(cli, "_host_config", lambda: None)
    monkeypatch.setattr("radar.providers.discovery.discover", lambda home: [])
    assert cli._setup(ctx, yes=True) == 0
    assert "자동으로 진행하는 작업 유형" in capsys.readouterr().out
    assert ctx.settings["owner"]["language"] == "ko"
    assert ctx.settings["mode"] == "shadow" and not ctx.settings["notifications"]["enabled"]
    assert ctx.settings["observation"]["local_sessions"] and ctx.settings["warmup"]["months"] == 12
    assert not ctx.spawned


def test_localized_checklists_use_the_same_items():
    for items in checklists.CHECKLISTS.values():
        for item in items:
            label = checklists.label(item, "ko-KR")
            assert label != item
            assert checklists.canonical_item(label, items) == item
    assert consolidate._lang({"owner": {"language": "KO_kr"}}) == "Korean"


def test_report_keeps_date_only_values_and_custom_checklist_entries():
    items = [{"item": "order confirmed", "status": "done"}, {"item": "Check model <A>"}]
    task = {"title": "주문", "due_at": "2026-01-01", "checklist": items}
    page = render_task_report(task, signals=[], proposals=[], facts=[], language="ko_KR", tz="America/Los_Angeles")
    assert "2026년 01월 01일" in page and "주문 확인" in page and "Check model &lt;A&gt;" in page
    assert items[0]["item"] == "order confirmed"
    assert checklists.display_items(items, "en") == items


def test_conflict_uses_delivery_dates_and_excludes_cancellation_deadlines():
    trip = {"kind": "trip", "title": "출장", "entities": {"dates": [
        {"label": "출발", "when": "2026-10-13"}, {"label": "도착", "when": "2026-10-16"},
        {"label": "항공편 취소 기한", "when": "2026-10-11"},
    ]}}
    parcel = {"category": "purchase", "title": "주문", "entities": {"dates": [
        {"label": "배송 예정일", "when": "2026-10-14"},
    ]}}
    result = conflicts.away_checks(parcel, [trip], language="ko-KR")
    assert len(result) == 1 and "10월 14일" in result[0]["description"]
    assert conflicts.travel_days(trip) == ("2026-10-13", "2026-10-16")
    parcel["entities"]["dates"][0]["label"] = "배송 취소 마감"
    assert conflicts.away_checks(parcel, [trip], language="ko") == []
