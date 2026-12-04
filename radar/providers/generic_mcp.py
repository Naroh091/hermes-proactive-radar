"""Configurable adapter for mail MCP servers the registry does not recognise.

Config shape (under the source):
    provider: generic_mcp
    mapping:
      search: {tool: search_messages, args: {q: "{query}", limit: "{max_results}"}, parser: gmail_text}
      read:   {tool: get_message, args: {id: "{message_id}"}, parser: gmail_text}
      thread: {tool: get_thread, args: {id: "{thread_id}"}, parser: text}
Argument templates are formatted with the call parameters; ``parser`` selects how the result is read.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable

from . import mcp_parsing as parse
from .base import MailMessage, MailProvider, MailSearchError, ProviderError

_PARSERS = ("gmail_text", "text", "json")


def _json_message(item: dict[str, Any], *, message_id: str = "") -> MailMessage:
    """Accept both flat MCP results and Gmail-style results with nested headers."""
    headers = item.get("headers") if isinstance(item.get("headers"), dict) else {}
    date = str(item.get("date") or headers.get("date") or "")
    epoch = parse.parse_date(date)
    received_ms = str(item.get("internalDate") or item.get("internal_date") or "")
    if received_ms.isdigit():
        # Gmail's `after:` search uses receipt time, which can differ substantially
        # from a sender-controlled Date header. Keep the cursor on the same clock.
        epoch = int(received_ms) / 1000
        date = date or datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat()
    body = str(item.get("body") or item.get("text") or "")
    if not body and isinstance(item.get("html"), str):
        body = parse.html_to_text(item["html"])
    snippet = str(item.get("snippet") or " ".join(body.split())[:500])
    return MailMessage(
        id=str(message_id or item.get("id") or ""),
        thread_id=str(item.get("threadId") or item.get("thread_id") or ""),
        subject=str(item.get("subject") or headers.get("subject") or ""),
        sender=str(item.get("from") or item.get("sender") or headers.get("from") or ""),
        to=str(item.get("to") or headers.get("to") or ""),
        date=date, epoch=epoch, body=body[:20000], snippet=snippet[:500],
        labels=[str(label) for label in (item.get("labelIds") or item.get("label_ids") or []) if isinstance(label, str)],
    )


class GenericMcpMailProvider(MailProvider):
    provider_id = "generic_mcp"

    def __init__(self, call_mcp: Callable[..., Any], server: str, mapping: dict[str, Any], *, timeout: float = 30):
        if not isinstance(mapping, dict) or "search" not in mapping or "read" not in mapping:
            raise ValueError("generic_mcp mapping requires search and read operations")
        self.call_mcp = call_mcp
        self.server = server
        self.mapping = mapping
        self.timeout = timeout

    def _invoke(self, operation: str, *, omit_args: tuple[str, ...] = (), **params: Any) -> tuple[Any, str]:
        spec = self.mapping.get(operation)
        if not isinstance(spec, dict) or not spec.get("tool"):
            raise ProviderError(f"operation {operation} is not mapped")
        args = {}
        for key, template in (spec.get("args") or {}).items():
            if key in omit_args:
                continue
            value = template
            if isinstance(template, str):
                try:
                    value = template.format(**params)
                except (KeyError, IndexError):
                    value = template
                if template in ("{max_results}", "{limit}") and value.isdigit():
                    value = int(value)
            args[key] = value
        parser = spec.get("parser") or "gmail_text"
        if parser not in _PARSERS:
            raise ProviderError(f"unknown parser {parser}")
        try:
            raw = self.call_mcp(self.server, spec["tool"], args, timeout=self.timeout)
        except PermissionError:
            raise
        except Exception as exc:
            raise ProviderError(f"{self.server}/{spec['tool']}: {str(exc)[:200]}") from exc
        return raw, parser

    def _json_result(self, raw: Any) -> dict[str, Any] | list[Any]:
        if isinstance(raw, dict) and raw.get("truncated"):
            raise ProviderError(f"{self.server}: mail result was truncated")
        if isinstance(raw, dict) and raw.get("ok") is False:
            raise ProviderError(f"{self.server}: MCP call failed ({str(raw.get('error') or 'unknown')[:100]})")
        try:
            raw = json.loads(raw) if isinstance(raw, str) else raw
            if not isinstance(raw, (dict, list)):
                raise ValueError("invalid envelope")
            inner = raw if isinstance(raw, list) else parse.unwrap(raw)
            if isinstance(inner, str):
                inner = json.loads(inner)
        except (ValueError, TypeError) as exc:
            raise ProviderError(f"{self.server}: invalid JSON mail result") from exc
        if not isinstance(inner, (dict, list)):
            raise ProviderError(f"{self.server}: invalid JSON mail result")
        if isinstance(inner, dict) and (inner.get("isError") or inner.get("ok") is False or "error" in inner or inner.get("truncated")):
            raise ProviderError(f"{self.server}: {str(inner.get('error') or 'MCP mail call failed')[:100]}")
        return inner

    @property
    def supports_search_pages(self) -> bool:
        return (self.mapping.get("search") or {}).get("parser") == "json"

    def _page_size(self, max_results: int) -> int:
        spec = self.mapping.get("search") or {}
        return max(1, min(int(spec.get("page_size") or max_results), max_results))

    def _search_page(self, query: str, *, max_results: int, page_token: str) -> tuple[list[MailMessage], str]:
        try:
            raw, _ = self._invoke("search", query=query, max_results=self._page_size(max_results), page_token=page_token)
            inner = self._json_result(raw)
        except ProviderError as exc:
            raise MailSearchError(str(exc)) from exc
        if isinstance(inner, list):
            items, next_token = inner, ""
        else:
            if inner.get("connection_required"):
                raise ProviderError(f"{self.server}: mail connection required")
            items = inner.get("messages")
            if items is None:
                items = []
            next_token = str(inner.get("nextPageToken") or inner.get("next_page_token") or "")
        if not isinstance(items, list):
            raise ProviderError(f"{self.server}: mail search messages field is invalid")
        if next_token and "{page_token}" not in (self.mapping["search"].get("args") or {}).values():
            raise ProviderError(f"{self.server}: mail search has more pages but no page_token mapping")
        return [_json_message(item) for item in items if isinstance(item, dict) and item.get("id")], next_token

    def hydrate_search_result(self, message: MailMessage) -> MailMessage:
        if message.subject and message.sender and message.epoch:
            return message
        read = self.read(message.id)
        read.thread_id = read.thread_id or message.thread_id
        return read

    def search_batch(self, query: str, *, max_results: int, page_token: str = "") -> tuple[list[MailMessage], str]:
        messages: list[MailMessage] = []
        seen_tokens = {page_token}
        remaining = max(1, max_results)
        while remaining:
            page, page_token = self._search_page(query, max_results=remaining, page_token=page_token)
            messages.extend(page)
            if not page_token:
                break
            if page_token in seen_tokens:
                raise ProviderError(f"{self.server}: repeated mail page token")
            seen_tokens.add(page_token)
            remaining = max(0, remaining - max(1, len(page)))
        return messages, page_token

    def search(self, query: str, *, max_results: int = 20) -> list[MailMessage]:
        if self.supports_search_pages:
            messages, token = self.search_batch(query, max_results=max_results)
            if token:
                raise ProviderError(f"{self.server}: mail search exceeds max_results")
            return [self.hydrate_search_result(message) for message in messages]
        raw, _ = self._invoke("search", query=query, max_results=self._page_size(max_results), page_token="")
        text = parse.content_texts(raw)
        return [
            MailMessage(id=item["id"], subject=item["subject"], sender=item["from"], date=item["date"], epoch=item["epoch"])
            for item in parse.parse_search_blocks(text)
        ]

    def read(self, message_id: str) -> MailMessage:
        raw, parser = self._invoke("read", message_id=message_id)
        if parser == "json":
            # Apollo's bounded full read carries Gmail's receipt timestamp, but
            # refuses unusually large MIME trees. Its plain-text read remains
            # bounded and is enough to classify that message without losing it.
            read_args = (self.mapping.get("read") or {}).get("args") or {}
            if (isinstance(raw, dict) and raw.get("ok") is False
                    and raw.get("error") == "gmail_message_too_large"
                    and read_args.get("format") == "full"):
                raw, _ = self._invoke("read", message_id=message_id, omit_args=("format",))
            inner = self._json_result(raw)
            item = inner if isinstance(inner, dict) else {}
            if not item or not (item.get("id") or message_id):
                raise ProviderError(f"{self.server}: invalid mail read response")
            if item.get("connection_required"):
                raise PermissionError(f"{self.server}: mail connection required")
            return _json_message(item, message_id=message_id)
        detail = parse.parse_read_text(parse.content_texts(raw))
        if not detail:
            raise ProviderError(f"unreadable message {message_id}")
        body = detail.get("body") or ""
        return MailMessage(id=message_id, thread_id=detail.get("thread_id") or "", subject=detail.get("subject") or "",
                           sender=detail.get("sender") or "", date=detail.get("date") or "", body=body[:20000],
                           snippet=" ".join(body.split())[:500], epoch=parse.parse_date(detail.get("date") or ""))

    def thread(self, thread_id: str, *, max_chars: int = 4000) -> str:
        if not thread_id or "thread" not in self.mapping:
            return ""
        try:
            raw, _ = self._invoke("thread", thread_id=thread_id)
            return parse.content_texts(raw)[:max_chars]
        except (ProviderError, ValueError):
            return ""
