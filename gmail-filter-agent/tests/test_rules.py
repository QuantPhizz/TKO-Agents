"""Validation tests for the rules loader."""

from __future__ import annotations

import pytest

from src.rules import RuleValidationError, parse_ruleset


def test_valid_ruleset_loads():
    rs = parse_ruleset(
        {
            "settings": {"stop_on_first_match": True, "default_query": "newer_than:1d"},
            "rules": [
                {
                    "name": "Newsletters",
                    "match": {"from_contains": ["news@"]},
                    "actions": [{"add_label": "News"}, {"archive": True}],
                }
            ],
        }
    )
    assert rs.settings.stop_on_first_match is True
    assert rs.settings.default_query == "newer_than:1d"
    assert len(rs.rules) == 1
    assert rs.rules[0].actions[0].kind == "add_label"


def test_unknown_match_key_rejected():
    with pytest.raises(RuleValidationError, match="unknown match key"):
        parse_ruleset(
            {
                "rules": [
                    {"name": "r", "match": {"bogus": 1}, "actions": [{"star": True}]}
                ]
            }
        )


def test_unknown_action_rejected():
    with pytest.raises(RuleValidationError, match="unknown action"):
        parse_ruleset(
            {
                "rules": [
                    {
                        "name": "r",
                        "match": {"from_contains": ["a"]},
                        "actions": [{"zap": True}],
                    }
                ]
            }
        )


def test_bad_regex_rejected():
    with pytest.raises(RuleValidationError, match="invalid regex"):
        parse_ruleset(
            {
                "rules": [
                    {
                        "name": "r",
                        "match": {"subject_matches": "([unclosed"},
                        "actions": [{"star": True}],
                    }
                ]
            }
        )


def test_empty_match_rejected():
    with pytest.raises(RuleValidationError, match="no conditions"):
        parse_ruleset(
            {"rules": [{"name": "r", "match": {}, "actions": [{"star": True}]}]}
        )


def test_missing_name_rejected():
    with pytest.raises(RuleValidationError, match="missing a string 'name'"):
        parse_ruleset(
            {
                "rules": [
                    {"match": {"from_contains": ["a"]}, "actions": [{"star": True}]}
                ]
            }
        )


def test_duplicate_name_rejected():
    with pytest.raises(RuleValidationError, match="Duplicate rule name"):
        parse_ruleset(
            {
                "rules": [
                    {
                        "name": "dup",
                        "match": {"from_contains": ["a"]},
                        "actions": [{"star": True}],
                    },
                    {
                        "name": "dup",
                        "match": {"from_contains": ["b"]},
                        "actions": [{"star": True}],
                    },
                ]
            }
        )


def test_empty_actions_rejected():
    with pytest.raises(RuleValidationError, match="non-empty list"):
        parse_ruleset(
            {"rules": [{"name": "r", "match": {"from_contains": ["a"]}, "actions": []}]}
        )


def test_bool_action_requires_bool():
    with pytest.raises(RuleValidationError, match="must be true or false"):
        parse_ruleset(
            {
                "rules": [
                    {
                        "name": "r",
                        "match": {"from_contains": ["a"]},
                        "actions": [{"archive": "yes"}],
                    }
                ]
            }
        )


def test_no_rules_rejected():
    with pytest.raises(RuleValidationError, match="non-empty list"):
        parse_ruleset({"rules": []})
