"""Thin wrapper around the Gmail API.

This is the single choke point for all Gmail I/O: retries, label caching, and
message normalisation live here so the rest of the app (and the tests) never
touch the raw API surface directly.
"""

from __future__ import annotations

import logging
import random
import time
from typing import Any

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

logger = logging.getLogger(__name__)

_RETRYABLE_STATUS = {429, 500, 502, 503, 504}
_MAX_RETRIES = 5


def _execute(request: Any) -> Any:
    """Execute a Gmail API request with exponential backoff on transient errors."""
    for attempt in range(_MAX_RETRIES):
        try:
            return request.execute()
        except HttpError as exc:
            status = getattr(exc.resp, "status", None)
            status = int(status) if status is not None else None
            if status == 401:
                raise RuntimeError(
                    "Gmail returned 401 Unauthorized — token invalid or revoked. "
                    "Re-run `python -m src.cli auth`."
                ) from exc
            if status in _RETRYABLE_STATUS and attempt < _MAX_RETRIES - 1:
                sleep_s = (2**attempt) + random.random()
                logger.warning(
                    "Gmail API %s (attempt %d/%d); retrying in %.1fs",
                    status,
                    attempt + 1,
                    _MAX_RETRIES,
                    sleep_s,
                )
                time.sleep(sleep_s)
                continue
            raise
    raise RuntimeError("Exhausted Gmail API retries.")


class GmailClient:
    """Convenience wrapper over the Gmail users().* resource."""

    def __init__(self, service: Any, user_id: str = "me") -> None:
        self._service = service
        self._user_id = user_id
        self._label_cache: dict[str, str] | None = None  # name -> id

    @classmethod
    def from_credentials(cls, creds: Any, user_id: str = "me") -> GmailClient:
        service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        return cls(service, user_id=user_id)

    # ---- Labels -----------------------------------------------------------

    def _labels_by_name(self) -> dict[str, str]:
        if self._label_cache is None:
            resp = _execute(self._service.users().labels().list(userId=self._user_id))
            self._label_cache = {
                lbl["name"]: lbl["id"] for lbl in resp.get("labels", [])
            }
        return self._label_cache

    def label_id(self, name: str) -> str | None:
        return self._labels_by_name().get(name)

    def list_labels(self) -> list[str]:
        return sorted(self._labels_by_name().keys())

    def ensure_label(self, name: str) -> str:
        """Return the id for a label, creating it (and nested parents) if needed."""
        existing = self.label_id(name)
        if existing:
            return existing
        resp = _execute(
            self._service.users()
            .labels()
            .create(
                userId=self._user_id,
                body={
                    "name": name,
                    "labelListVisibility": "labelShow",
                    "messageListVisibility": "show",
                },
            )
        )
        logger.info("Created label: %s", name)
        if self._label_cache is not None:
            self._label_cache[name] = resp["id"]
        return resp["id"]

    def label_name(self, label_id: str) -> str | None:
        for name, lid in self._labels_by_name().items():
            if lid == label_id:
                return name
        return None

    # ---- Messages ---------------------------------------------------------

    def search_message_ids(self, query: str, max_results: int) -> list[str]:
        ids: list[str] = []
        page_token: str | None = None
        while len(ids) < max_results:
            resp = _execute(
                self._service.users()
                .messages()
                .list(
                    userId=self._user_id,
                    q=query,
                    pageToken=page_token,
                    maxResults=min(500, max_results - len(ids)),
                )
            )
            ids.extend(m["id"] for m in resp.get("messages", []))
            page_token = resp.get("nextPageToken")
            if not page_token:
                break
        return ids[:max_results]

    def get_message(self, message_id: str, *, include_body: bool) -> dict[str, Any]:
        fmt = "full" if include_body else "metadata"
        params: dict[str, Any] = {
            "userId": self._user_id,
            "id": message_id,
            "format": fmt,
        }
        if not include_body:
            params["metadataHeaders"] = ["From", "To", "Subject"]
        raw = _execute(self._service.users().messages().get(**params))
        return self.normalize_message(raw)

    def modify_message(
        self,
        message_id: str,
        add_label_ids: list[str],
        remove_label_ids: list[str],
    ) -> None:
        if not add_label_ids and not remove_label_ids:
            return
        _execute(
            self._service.users()
            .messages()
            .modify(
                userId=self._user_id,
                id=message_id,
                body={
                    "addLabelIds": add_label_ids,
                    "removeLabelIds": remove_label_ids,
                },
            )
        )

    def trash_message(self, message_id: str) -> None:
        _execute(
            self._service.users().messages().trash(userId=self._user_id, id=message_id)
        )

    def delete_message(self, message_id: str) -> None:
        """Permanently delete. Gated by the caller; not reversible."""
        _execute(
            self._service.users().messages().delete(userId=self._user_id, id=message_id)
        )

    # ---- Normalisation ----------------------------------------------------

    def normalize_message(self, raw: dict[str, Any]) -> dict[str, Any]:
        payload = raw.get("payload", {})
        headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}
        label_ids = raw.get("labelIds", [])
        label_names = [self.label_name(lid) or lid for lid in label_ids]
        return {
            "id": raw.get("id", ""),
            "from": (headers.get("from", "") or "").lower(),
            "to": (headers.get("to", "") or "").lower(),
            "subject": headers.get("subject", ""),
            "body": _extract_body(payload),
            "has_attachment": _has_attachment(payload),
            "is_unread": "UNREAD" in label_ids,
            "labels": label_names,
            "label_ids": label_ids,
        }


def _extract_body(payload: dict[str, Any]) -> str:
    """Best-effort plain-text body extraction from a Gmail payload."""
    import base64

    def decode(data: str) -> str:
        try:
            return base64.urlsafe_b64decode(data.encode("utf-8")).decode(
                "utf-8", errors="replace"
            )
        except (
            Exception
        ):  # noqa: BLE001 - defensive; malformed body must not crash a run
            return ""

    mime = payload.get("mimeType", "")
    body_data = payload.get("body", {}).get("data")
    if mime == "text/plain" and body_data:
        return decode(body_data)

    for part in payload.get("parts", []) or []:
        if part.get("mimeType") == "text/plain" and part.get("body", {}).get("data"):
            return decode(part["body"]["data"])
        nested = _extract_body(part)
        if nested:
            return nested
    return ""


def _has_attachment(payload: dict[str, Any]) -> bool:
    for part in payload.get("parts", []) or []:
        if part.get("filename"):
            return True
        if _has_attachment(part):
            return True
    return False
