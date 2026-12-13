"""Optional Gmail replies staged by a broker for the owner's browser approval."""
from __future__ import annotations

import json
import re
from typing import Any

from . import mcp_parsing as parse
from .base import ProviderError
from .generic_mcp import GenericMcpMailProvider

ACTION_ID = re.compile(r"[a-f0-9]{64}")
DEFAULT_REVIEW_SECONDS = 900


class ReviewedGenericMcpMailProvider(GenericMcpMailProvider):
    read_only = False
    default_reply_all = False

    def _review_result(self, operation: str, **params: Any) -> dict[str, Any]:
        raw, parser = self._invoke(operation, **params)
        try:
            if parser != "json" or (isinstance(raw, dict) and raw.get("truncated")):
                raise ValueError("review requires a complete JSON result")
            result = parse.unwrap(raw)
            if isinstance(result, str):
                result = json.loads(result)
            if not isinstance(result, dict) or result.get("isError") or result.get("connection_required"):
                raise ValueError("review requires a connected mail account")
        except (TypeError, ValueError) as exc:
            raise ProviderError(f"{self.server}: invalid {operation} result") from exc
        return result

    def reply(self, message_id: str, body: str, *, reply_all: bool = False,
              attachments: list[str] | None = None) -> dict[str, Any]:
        if reply_all or attachments:
            raise ProviderError("reviewed replies support one recipient and no attachments")
        prefix = str((self.mapping.get("reply") or {}).get("review_url_prefix") or "")
        if not prefix.startswith("https://"):
            raise ProviderError("reviewed replies require the broker's HTTPS review prefix")
        result = self._review_result("reply", message_id=message_id, body=body)
        action_id = str(result.get("action_id") or "")
        if not ACTION_ID.fullmatch(action_id) or result.get("review_url") != prefix + action_id or result.get("status") != "pending":
            raise ProviderError("mail broker did not create a reviewable reply")
        return result

    def reply_review_status(self, action_id: str) -> str:
        if not ACTION_ID.fullmatch(action_id):
            raise ProviderError("invalid reviewed reply ID")
        result = self._review_result("reply_status", action_id=action_id)
        if result.get("id", action_id) != action_id or result.get("status") not in {"pending", "completed", "expired", "uncertain"}:
            raise ProviderError("invalid reviewed reply status")
        return result["status"]

    def capabilities(self) -> dict[str, bool]:
        return {**super().capabilities(), "reply": True}
