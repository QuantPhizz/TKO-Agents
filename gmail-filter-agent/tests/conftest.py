"""Shared test fixtures, including an in-memory fake Gmail client.

The fake mimics the GmailClient interface used by engine/actions so tests never
touch the network.
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))


class FakeGmailClient:
    def __init__(self, messages: dict[str, dict]) -> None:
        # message_id -> normalised message dict
        self._messages = messages
        self._labels: dict[str, str] = {
            "INBOX": "INBOX",
            "UNREAD": "UNREAD",
            "STARRED": "STARRED",
        }
        self.modify_calls: list[tuple[str, list[str], list[str]]] = []
        self.trashed: list[str] = []
        self.deleted: list[str] = []
        self.created_labels: list[str] = []

    def search_message_ids(self, query: str, max_results: int) -> list[str]:
        return list(self._messages.keys())[:max_results]

    def get_message(self, message_id: str, *, include_body: bool) -> dict:
        return self._messages[message_id]

    def list_labels(self) -> list[str]:
        return sorted(self._labels.keys())

    def label_id(self, name: str) -> str | None:
        return self._labels.get(name)

    def ensure_label(self, name: str) -> str:
        if name not in self._labels:
            self._labels[name] = f"Label_{len(self._labels)}"
            self.created_labels.append(name)
        return self._labels[name]

    def modify_message(
        self, message_id: str, add_label_ids: list[str], remove_label_ids: list[str]
    ) -> None:
        self.modify_calls.append((message_id, add_label_ids, remove_label_ids))

    def trash_message(self, message_id: str) -> None:
        self.trashed.append(message_id)

    def delete_message(self, message_id: str) -> None:
        self.deleted.append(message_id)


@pytest.fixture
def make_message():
    def _make(**overrides) -> dict:
        base = {
            "id": "m1",
            "from": "someone@example.com",
            "to": "me@example.com",
            "subject": "Hello",
            "body": "",
            "has_attachment": False,
            "is_unread": True,
            "labels": ["INBOX", "UNREAD"],
            "label_ids": ["INBOX", "UNREAD"],
        }
        base.update(overrides)
        return base

    return _make
