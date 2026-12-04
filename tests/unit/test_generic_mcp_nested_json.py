"""An ID-only mail search must be hydrated before rules judge the message."""
from __future__ import annotations

import json
from datetime import timedelta
from email.utils import format_datetime

import pytest

from conftest import NOW, active_config
from radar.providers.base import MailMessage, MailProvider, ProviderError
from radar.providers.generic_mcp import GenericMcpMailProvider
from radar.sources.gmail import GmailSource


MAPPING = {
    "search": {"tool": "gmail_search", "args": {"account": "123", "query": "{query}", "limit": "{max_results}", "page_token": "{page_token}"},
               "page_size": 20, "parser": "json"},
    "read": {"tool": "gmail_get", "args": {"account": "123", "message_id": "{message_id}"}, "parser": "json"},
}


def test_id_only_search_reads_nested_headers_before_triage():
    calls = []

    def call(server, tool, args, *, timeout):
        calls.append((server, tool, args))
        if tool == "gmail_search":
            return {"ok": True, "result": {"messages": [{"id": "ab12", "threadId": "ff11"}]}}
        return {"ok": True, "result": {
            "id": "ab12", "thread_id": "ff11", "headers": {
                "from": "Friend <friend@example.test>", "to": "me@example.test", "subject": "Dinner"},
            "internal_date": "1795953600000", "text": "Please confirm dinner.", "label_ids": ["INBOX"],
        }}

    provider = GenericMcpMailProvider(call, "apollo-gmail", MAPPING)
    messages = provider.search("in:inbox", max_results=20)
    assert len(messages) == 1
    mail = messages[0]
    assert (mail.id, mail.thread_id, mail.subject, mail.sender, mail.to) == (
        "ab12", "ff11", "Dinner", "Friend <friend@example.test>", "me@example.test")
    assert mail.epoch == 1795953600 and mail.body == "Please confirm dinner."
    assert calls == [
        ("apollo-gmail", "gmail_search", {"account": "123", "query": "in:inbox", "limit": 20, "page_token": ""}),
        ("apollo-gmail", "gmail_get", {"account": "123", "message_id": "ab12"}),
    ]


def test_native_hermes_mcp_json_string_is_ingested():
    def call(_server, tool, _args, *, timeout):
        if tool == "gmail_search":
            value = {"messages": [{"id": "ab12", "threadId": "ff11"}]}
        else:
            value = {"id": "ab12", "thread_id": "ff11", "headers": {
                "from": "Friend <friend@example.test>", "subject": "Dinner",
                "date": "Sun, 29 Nov 2026 12:00:00 +0000"}, "text": "Please confirm."}
        return {"ok": True, "result": json.dumps(value)}

    messages = GenericMcpMailProvider(call, "apollo-gmail", MAPPING).search("in:inbox")
    assert len(messages) == 1
    assert messages[0].subject == "Dinner"
    assert messages[0].body == "Please confirm."
    assert messages[0].epoch is not None


def test_gmail_receipt_time_overrides_sender_date_for_cursor():
    read = {"id": "ab12", "headers": {"date": "Sat, 28 Nov 2026 12:00:00 +0000"},
            "internalDate": "1795953600000", "text": "Please confirm."}
    provider = GenericMcpMailProvider(
        lambda *_a, **_kw: {"ok": True, "result": json.dumps(read)}, "apollo-gmail", MAPPING)
    assert provider.read("ab12").epoch == 1795953600


def test_full_format_html_only_mail_keeps_visible_text():
    read = {"id": "ab12", "headers": {"subject": "Reservation"},
            "internalDate": "1795953600000", "text": "", "html": "<p>Confirm by Friday</p>"}
    provider = GenericMcpMailProvider(
        lambda *_a, **_kw: {"ok": True, "result": json.dumps(read)}, "apollo-gmail", MAPPING)
    assert provider.read("ab12").body == "Confirm by Friday"


def test_oversized_full_read_retries_bounded_plain_text():
    seen = []
    mapping = {**MAPPING, "read": {**MAPPING["read"],
                                    "args": {**MAPPING["read"]["args"], "format": "full"}}}

    def call(_server, _tool, args, *, timeout):
        seen.append(dict(args))
        if args.get("format") == "full":
            return {"ok": False, "error": "gmail_message_too_large"}
        return {"ok": True, "result": json.dumps({"id": "ab12", "headers": {
            "from": "Friend <friend@example.test>", "subject": "Long note",
            "date": "Sun, 29 Nov 2026 12:00:00 +0000"}, "text": "Read the summary."})}

    mail = GenericMcpMailProvider(call, "apollo-gmail", mapping).read("ab12")
    assert mail.subject == "Long note" and mail.body == "Read the summary."
    assert [args.get("format") for args in seen] == ["full", None]


@pytest.mark.parametrize("raw", [
    {"ok": True, "result": "not JSON"},
    {"ok": True, "result": json.dumps({"messages": "bad format"})},
    {"ok": True, "result": {"isError": True, "content": []}},
    {"ok": True, "result": json.dumps({"messages": []}), "truncated": True},
])
def test_malformed_or_truncated_native_result_fails_closed(raw):
    provider = GenericMcpMailProvider(lambda *_a, **_kw: raw, "apollo-gmail", MAPPING)
    with pytest.raises(ProviderError):
        provider.search("in:inbox")


@pytest.mark.parametrize("value", [{}, {"resultSizeEstimate": 0}, {"unread_count": 0}])
def test_empty_json_results_from_existing_mappings(value):
    provider = GenericMcpMailProvider(
        lambda *_args, **_kwargs: {"ok": True, "result": value}, "gmail", MAPPING)
    assert provider.search("in:inbox") == []


def test_unreadable_message_is_recorded_after_bounded_retries(store):
    cfg = active_config()
    store.add_source(source_id="gmail", kind="gmail", account_ref="me@example.test", resource_scope={}, retention_days=30,
                     now=NOW.isoformat())
    reads = []

    def call(_server, tool, args, *, timeout):
        if tool == "gmail_search":
            return {"messages": [{"id": "missing"}, {"id": "next"}]}
        mid = args["message_id"]
        reads.append(mid)
        if mid == "missing":
            return {"ok": False, "error": "message not found"}
        return {"id": mid, "subject": "Reservation", "from": "sender@example.test",
                "internalDate": int(NOW.timestamp() * 1000) - 1000, "text": "Please confirm."}

    provider = GenericMcpMailProvider(call, "gmail", MAPPING)
    for attempt in range(1, 4):
        now = NOW + timedelta(minutes=5 * (attempt - 1))
        result = GmailSource(store.get_source("gmail"), cfg, store, provider=provider).sync(now)
        store.update_source_cursor("gmail", result.cursor, now.isoformat(), success=result.error is None)
        if attempt < 3:
            assert result.error and result.cursor["read_failures"] == {"missing": attempt}
            assert "after_epoch" not in result.cursor

    assert result.error is None and (result.added, result.ignored) == (1, 1)
    assert "read_failures" not in result.cursor
    assert result.cursor["after_epoch"] == int(NOW.timestamp())
    assert reads == ["missing", "missing", "missing", "next"]
    [skipped] = store.list_signals(status="ignored")
    assert (skipped["external_ref"], skipped["triage_reason"]) == ("missing", "gmail_read_failed")


def test_broker_reconnection_is_a_read_error_not_an_empty_mailbox():
    provider = GenericMcpMailProvider(
        lambda *_args, **_kwargs: {"ok": True, "result": {"connection_required": True}},
        "apollo-gmail", MAPPING)
    with pytest.raises(ProviderError, match="connection required"):
        provider.search("in:inbox")


def test_paged_search_collects_every_message_before_advancing_the_cursor():
    pages = []

    def call(_server, _tool, args, *, timeout):
        pages.append(args)
        start = 20 if args["page_token"] else 0
        rows = [{"id": f"m{n}", "subject": f"Subject {n}", "from": "sender@example.test",
                 "date": "Sun, 29 Nov 2026 12:00:00 +0000"} for n in range(start, min(start + args["limit"], 21))]
        return {"ok": True, "result": {"messages": rows, **({"nextPageToken": "page-2"} if start == 0 else {})}}

    provider = GenericMcpMailProvider(call, "apollo-gmail", MAPPING)
    assert len(provider.search("in:inbox", max_results=100)) == 21
    assert [row["limit"] for row in pages] == [20, 20]
    assert [row["page_token"] for row in pages] == ["", "page-2"]
    with pytest.raises(ProviderError, match="exceeds max_results"):
        provider.search("in:inbox", max_results=20)


def test_sync_resumes_mailbox_backlog_in_the_same_search_window(store):
    cfg = active_config(limits={"events_per_source_cycle": 2})
    store.add_source(source_id="gmail", kind="gmail", account_ref="me@example.test", resource_scope={}, retention_days=30,
                     now=NOW.isoformat())
    previous = int((NOW - timedelta(hours=1)).timestamp())
    store.update_source_cursor("gmail", {"after_epoch": previous}, NOW.isoformat())
    searches = []

    def call(_server, tool, args, *, timeout):
        if tool == "gmail_search":
            searches.append(args)
            if not args["page_token"]:
                return {"messages": [{"id": "m3"}, {"id": "m2"}], "nextPageToken": "older"}
            assert args["page_token"] == "older"
            return {"messages": [{"id": "m1"}]}
        return {"id": args["message_id"], "subject": "Reservation", "from": "sender@example.test",
                "internalDate": int((NOW - timedelta(minutes=10)).timestamp() * 1000), "text": "Please confirm."}

    provider = GenericMcpMailProvider(call, "apollo-gmail", MAPPING)
    first = GmailSource(store.get_source("gmail"), cfg, store, provider=provider).sync(NOW)
    assert first.error is None and first.added == 2
    assert first.cursor["after_epoch"] == previous
    store.update_source_cursor("gmail", first.cursor, NOW.isoformat())

    second = GmailSource(store.get_source("gmail"), cfg, store, provider=provider).sync(NOW + timedelta(minutes=5))
    assert second.error is None and second.added == 1
    assert second.cursor["after_epoch"] == int(NOW.timestamp())
    assert "search_window" not in second.cursor
    assert [call["page_token"] for call in searches] == ["", "older"]
    assert searches[0]["query"] == searches[1]["query"]
    assert {signal["external_ref"] for signal in store.list_signals()} == {"m1", "m2", "m3"}


def test_sync_plain_text_fallback_cannot_skip_later_mail(store):
    cfg = active_config()
    store.add_source(source_id="gmail", kind="gmail", account_ref="me@example.test", resource_scope={}, retention_days=30,
                     now=NOW.isoformat())
    mapping = {**MAPPING, "read": {**MAPPING["read"], "args": {**MAPPING["read"]["args"], "format": "full"}}}
    later = NOW + timedelta(minutes=5)
    mailbox = {"oversized": NOW - timedelta(seconds=1)}

    def call(_server, tool, args, *, timeout):
        if tool == "gmail_search":
            query = dict(part.split(":", 1) for part in args["query"].split() if part.startswith(("after:", "before:")))
            return {"messages": [{"id": mid} for mid, received in mailbox.items()
                                 if int(query["after"]) <= received.timestamp() < int(query["before"])]}
        if args["message_id"] == "oversized" and args.get("format") == "full":
            return {"ok": False, "error": "gmail_message_too_large"}
        message = {"id": args["message_id"], "subject": "Reservation", "from": "sender@example.test", "text": "Please confirm."}
        if args["message_id"] == "oversized":
            return {**message, "date": format_datetime(NOW + timedelta(hours=1))}
        return {**message, "internalDate": int(later.timestamp() * 1000)}

    provider = GenericMcpMailProvider(call, "apollo-gmail", mapping)
    first = GmailSource(store.get_source("gmail"), cfg, store, provider=provider).sync(NOW)
    assert first.error is None and first.added == 1
    assert first.cursor["after_epoch"] == int(NOW.timestamp())
    store.update_source_cursor("gmail", first.cursor, NOW.isoformat())

    mailbox["later"] = later
    second = GmailSource(store.get_source("gmail"), cfg, store, provider=provider).sync(later + timedelta(seconds=1))
    assert second.error is None and second.added == 1
    assert store.signal_exists("gmail", "later")


def test_rejected_continuation_restarts_the_same_window(store):
    store.add_source(source_id="gmail", kind="gmail", account_ref="me@example.test", resource_scope={}, retention_days=30,
                     now=NOW.isoformat())
    previous = int((NOW - timedelta(hours=1)).timestamp())
    cutoff = int(NOW.timestamp())
    window = {"query": f"after:{previous} before:{cutoff}", "before": cutoff, "page_token": "expired"}
    store.update_source_cursor("gmail", {"after_epoch": previous, "search_window": window}, NOW.isoformat())
    searches = []

    def call(_server, tool, args, *, timeout):
        assert tool == "gmail_search"
        searches.append((args["query"], args["page_token"]))
        if args["page_token"]:
            return {"ok": False, "error": "Invalid page token"}
        return {"messages": []}

    provider = GenericMcpMailProvider(call, "apollo-gmail", MAPPING)
    failed = GmailSource(store.get_source("gmail"), active_config(), store, provider=provider).sync(NOW)
    assert failed.error and failed.cursor["after_epoch"] == previous
    store.update_source_cursor("gmail", failed.cursor, NOW.isoformat(), success=False)

    retried = GmailSource(store.get_source("gmail"), active_config(), store, provider=provider).sync(NOW + timedelta(minutes=5))
    assert retried.error is None and retried.cursor["after_epoch"] == cutoff
    assert "search_window" not in retried.cursor
    assert searches == [(window["query"], "expired"), (window["query"], "")]


class _Listed(MailProvider):
    """A provider whose search already says who wrote and about what, and whose read fails for one message."""

    def __init__(self, error):
        self.error, self.reads = error, []

    def search(self, query, *, max_results=20):
        stamp = NOW.timestamp()
        return [MailMessage(id="stuck", subject="Reservation", sender="booking@example.test", epoch=stamp - 20),
                MailMessage(id="fine", subject="Invoice for March", sender="billing@example.test", epoch=stamp - 10)]

    def read(self, message_id):
        self.reads.append(message_id)
        if message_id == "stuck":
            raise self.error
        return MailMessage(id=message_id, subject="Invoice for March", sender="billing@example.test", body="Please confirm.")


@pytest.mark.parametrize("error", [ProviderError("read unavailable"), ValueError("header does not parse")])
def test_a_message_that_never_reads_goes_in_with_what_the_search_told_and_holds_nothing_back(store, error):
    """Mail is not dropped for a body that would not load, and one message never stops the mailbox, whatever the
    error: before, a failure that was not the provider's left the sweep with its count unsaved, every cycle."""
    cfg = active_config()
    store.add_source(source_id="gmail", kind="gmail", account_ref="me@example.test", resource_scope={}, retention_days=30,
                     now=NOW.isoformat())
    provider = _Listed(error)
    for attempt in range(1, 4):
        now = NOW + timedelta(minutes=5 * (attempt - 1))
        result = GmailSource(store.get_source("gmail"), cfg, store, provider=provider).sync(now)
        store.update_source_cursor("gmail", result.cursor, now.isoformat(), success=result.error is None)
        if attempt < 3:
            assert result.error and result.cursor["read_failures"] == {"stuck": attempt}
            assert not store.signal_exists("gmail", "stuck") and not store.signal_exists("gmail", "fine")
    assert result.error is None and result.added == 2 and "read_failures" not in result.cursor
    kept = {s["external_ref"]: s for s in store.list_signals(status="pending")}
    assert set(kept) == {"stuck", "fine"} and kept["stuck"]["title"] == "Reservation"


def test_a_lost_connection_is_not_counted_against_a_message(store):
    cfg = active_config()
    store.add_source(source_id="gmail", kind="gmail", account_ref="me@example.test", resource_scope={}, retention_days=30,
                     now=NOW.isoformat())
    result = GmailSource(store.get_source("gmail"), cfg, store, provider=_Listed(PermissionError("mail connection required"))).sync(NOW)
    assert result.error == "mail connection required" and "read_failures" not in result.cursor
