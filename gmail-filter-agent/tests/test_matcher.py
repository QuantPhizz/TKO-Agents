"""Unit tests for the pure matching logic."""

from __future__ import annotations

from src.matcher import matches, matching_rules
from src.rules import parse_ruleset


def _spec(match: dict):
    rs = parse_ruleset(
        {"rules": [{"name": "r", "match": match, "actions": [{"star": True}]}]}
    )
    return rs.rules[0].match


def test_from_contains_matches(make_message):
    spec = _spec({"from_contains": ["newsletter@"]})
    assert matches(spec, make_message(**{"from": "newsletter@site.com"}))


def test_from_contains_case_insensitive(make_message):
    spec = _spec({"from_contains": ["Newsletter@"]})
    assert matches(spec, make_message(**{"from": "NEWSLETTER@site.com"}))


def test_from_contains_non_match(make_message):
    spec = _spec({"from_contains": ["newsletter@"]})
    assert not matches(spec, make_message(**{"from": "friend@site.com"}))


def test_subject_matches_regex(make_message):
    spec = _spec({"subject_matches": r".*(digest|weekly).*"})
    assert matches(spec, make_message(subject="Your WEEKLY digest"))
    assert not matches(spec, make_message(subject="Lunch?"))


def test_and_semantics_all_must_pass(make_message):
    spec = _spec({"from_contains": ["news@"], "subject_contains": ["update"]})
    assert matches(
        spec, make_message(**{"from": "news@x.com", "subject": "big update"})
    )
    assert not matches(
        spec, make_message(**{"from": "news@x.com", "subject": "unrelated"})
    )


def test_any_of_or_semantics(make_message):
    spec = _spec(
        {"any_of": {"subject_contains": ["receipt"], "from_contains": ["billing@"]}}
    )
    assert matches(spec, make_message(subject="Your receipt"))
    assert matches(spec, make_message(**{"from": "billing@x.com"}))
    assert not matches(spec, make_message(subject="hi", **{"from": "a@b.com"}))


def test_top_level_and_any_of_combined(make_message):
    spec = _spec(
        {
            "from_contains": ["shop@"],
            "any_of": {"subject_contains": ["receipt", "invoice"]},
        }
    )
    assert matches(
        spec, make_message(**{"from": "shop@x.com", "subject": "your invoice"})
    )
    # top-level fails -> no match even if any_of passes
    assert not matches(
        spec, make_message(**{"from": "other@x.com", "subject": "your invoice"})
    )


def test_has_attachment(make_message):
    spec = _spec({"has_attachment": True})
    assert matches(spec, make_message(has_attachment=True))
    assert not matches(spec, make_message(has_attachment=False))


def test_is_unread(make_message):
    spec = _spec({"is_unread": True})
    assert matches(spec, make_message(is_unread=True))
    assert not matches(spec, make_message(is_unread=False))


def test_label_is(make_message):
    spec = _spec({"label_is": "Work"})
    assert matches(spec, make_message(labels=["INBOX", "Work"]))
    assert not matches(spec, make_message(labels=["INBOX"]))


def test_stop_on_first_match():
    rs = parse_ruleset(
        {
            "rules": [
                {
                    "name": "a",
                    "match": {"from_contains": ["x@"]},
                    "actions": [{"star": True}],
                },
                {
                    "name": "b",
                    "match": {"from_contains": ["x@"]},
                    "actions": [{"star": True}],
                },
            ]
        }
    )
    msg = {"from": "x@y.com", "subject": "", "body": "", "labels": [], "label_ids": []}
    assert len(matching_rules(rs.rules, msg, stop_on_first_match=True)) == 1
    assert len(matching_rules(rs.rules, msg, stop_on_first_match=False)) == 2
