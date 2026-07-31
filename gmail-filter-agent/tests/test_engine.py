"""Engine tests: dry-run safety, apply correctness, idempotency, gating."""

from __future__ import annotations

import pytest

from src.engine import run
from src.rules import parse_ruleset
from tests.conftest import FakeGmailClient


def _ruleset(rules, **settings):
    return parse_ruleset({"settings": settings, "rules": rules})


def test_dry_run_mutates_nothing(make_message):
    msg = make_message(**{"from": "news@x.com"})
    client = FakeGmailClient({"m1": msg})
    rs = _ruleset(
        [
            {
                "name": "n",
                "match": {"from_contains": ["news@"]},
                "actions": [{"add_label": "News"}],
            }
        ]
    )

    summary = run(client, rs, apply=False, max_actions=100)

    assert summary.matched == 1
    assert client.modify_calls == []
    assert client.trashed == []
    assert client.created_labels == []


def test_apply_adds_label(make_message):
    msg = make_message(**{"from": "news@x.com"})
    client = FakeGmailClient({"m1": msg})
    rs = _ruleset(
        [
            {
                "name": "n",
                "match": {"from_contains": ["news@"]},
                "actions": [{"add_label": "News"}],
            }
        ]
    )

    summary = run(client, rs, apply=True, max_actions=100)

    assert summary.applied == 1
    assert "News" in client.created_labels
    assert len(client.modify_calls) == 1
    _mid, add_ids, remove_ids = client.modify_calls[0]
    assert add_ids  # a label id was added
    assert remove_ids == []


def test_apply_archive_and_mark_read(make_message):
    msg = make_message(**{"from": "news@x.com"})
    client = FakeGmailClient({"m1": msg})
    rs = _ruleset(
        [
            {
                "name": "n",
                "match": {"from_contains": ["news@"]},
                "actions": [{"mark_read": True}, {"archive": True}],
            }
        ]
    )

    run(client, rs, apply=True, max_actions=100)

    _mid, _add_ids, remove_ids = client.modify_calls[0]
    assert "UNREAD" in remove_ids
    assert "INBOX" in remove_ids


def test_trash_action(make_message):
    msg = make_message(**{"from": "spam@x.com"})
    client = FakeGmailClient({"m1": msg})
    rs = _ruleset(
        [
            {
                "name": "s",
                "match": {"from_contains": ["spam@"]},
                "actions": [{"trash": True}],
            }
        ]
    )

    run(client, rs, apply=True, max_actions=100)

    assert client.trashed == ["m1"]


def test_idempotency_second_run_is_noop(make_message):
    # Message already has the target label and is already read/archived.
    msg = make_message(
        **{"from": "news@x.com"},
        labels=["News"],
        label_ids=["News"],
        is_unread=False,
    )
    client = FakeGmailClient({"m1": msg})
    rs = _ruleset(
        [
            {
                "name": "n",
                "match": {"from_contains": ["news@"]},
                "actions": [
                    {"add_label": "News"},
                    {"mark_read": True},
                    {"archive": True},
                ],
            }
        ]
    )

    summary = run(client, rs, apply=True, max_actions=100)

    assert summary.matched == 1
    assert summary.skipped_noop == 1
    assert summary.applied == 0
    assert client.modify_calls == []


def test_stop_on_first_match_only_first_rule(make_message):
    msg = make_message(**{"from": "x@y.com"})
    client = FakeGmailClient({"m1": msg})
    rs = _ruleset(
        [
            {
                "name": "a",
                "match": {"from_contains": ["x@"]},
                "actions": [{"add_label": "A"}],
            },
            {
                "name": "b",
                "match": {"from_contains": ["x@"]},
                "actions": [{"add_label": "B"}],
            },
        ],
        stop_on_first_match=True,
    )

    run(client, rs, apply=True, max_actions=100)

    assert "A" in client.created_labels
    assert "B" not in client.created_labels


def test_permanent_delete_gated(make_message):
    msg = make_message(**{"from": "x@y.com"})
    client = FakeGmailClient({"m1": msg})
    rs = _ruleset(
        [
            {
                "name": "d",
                "match": {"from_contains": ["x@"]},
                "actions": [{"permanent_delete": True}],
            }
        ]
    )

    with pytest.raises(PermissionError):
        run(client, rs, apply=True, max_actions=100, allow_permanent_delete=False)

    assert client.deleted == []


def test_permanent_delete_allowed_when_opted_in(make_message):
    msg = make_message(**{"from": "x@y.com"})
    client = FakeGmailClient({"m1": msg})
    rs = _ruleset(
        [
            {
                "name": "d",
                "match": {"from_contains": ["x@"]},
                "actions": [{"permanent_delete": True}],
            }
        ]
    )

    run(client, rs, apply=True, max_actions=100, allow_permanent_delete=True)

    assert client.deleted == ["m1"]
