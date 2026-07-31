"""Load and validate rules from YAML into typed objects.

This module performs no I/O against Gmail. It reads a YAML file, validates every
rule, and returns dataclasses the engine and matcher can consume. Validation is
strict: unknown keys, bad regexes, and empty matches are hard errors so problems
surface before a single Gmail call is made.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import yaml

VALID_MATCH_KEYS = {
    "from_contains",
    "from_matches",
    "to_contains",
    "subject_contains",
    "subject_matches",
    "body_contains",
    "has_attachment",
    "is_unread",
    "older_than",
    "newer_than",
    "label_is",
    "any_of",
}

VALID_ACTION_KEYS = {
    "add_label",
    "remove_label",
    "mark_read",
    "mark_unread",
    "star",
    "unstar",
    "archive",
    "trash",
    "forward_to",
    "permanent_delete",
}

# Actions whose value is a boolean toggle rather than a payload.
_BOOL_ACTIONS = {
    "mark_read",
    "mark_unread",
    "star",
    "unstar",
    "archive",
    "trash",
    "permanent_delete",
}

# Match keys that require compiled regex.
_REGEX_KEYS = {"from_matches", "subject_matches"}

# Match keys that expect a list of substrings.
_LIST_KEYS = {"from_contains", "to_contains", "subject_contains", "body_contains"}


class RuleValidationError(Exception):
    """Raised when a rules file is structurally invalid."""


@dataclass
class MatchSpec:
    """A compiled set of conditions. `any_of` holds nested OR conditions."""

    conditions: dict[str, Any] = field(default_factory=dict)
    any_of: dict[str, Any] | None = None

    def is_empty(self) -> bool:
        return not self.conditions and not self.any_of


@dataclass
class Action:
    kind: str
    value: Any


@dataclass
class Rule:
    name: str
    match: MatchSpec
    actions: list[Action]


@dataclass
class Settings:
    stop_on_first_match: bool = False
    default_query: str = "newer_than:7d"


@dataclass
class RuleSet:
    settings: Settings
    rules: list[Rule]


def _compile_conditions(raw: dict[str, Any], rule_name: str) -> dict[str, Any]:
    """Validate and normalise a flat dict of match conditions."""
    compiled: dict[str, Any] = {}
    for key, value in raw.items():
        if key == "any_of":
            raise RuleValidationError(
                f"Rule '{rule_name}': 'any_of' cannot be nested inside 'any_of'."
            )
        if key not in VALID_MATCH_KEYS:
            raise RuleValidationError(
                f"Rule '{rule_name}': unknown match key '{key}'. "
                f"Valid keys: {sorted(VALID_MATCH_KEYS)}"
            )
        if key in _REGEX_KEYS:
            if not isinstance(value, str):
                raise RuleValidationError(
                    f"Rule '{rule_name}': '{key}' must be a regex string."
                )
            try:
                compiled[key] = re.compile(value, re.IGNORECASE)
            except re.error as exc:
                raise RuleValidationError(
                    f"Rule '{rule_name}': invalid regex for '{key}': {exc}"
                ) from exc
        elif key in _LIST_KEYS:
            if isinstance(value, str):
                value = [value]
            if not isinstance(value, list) or not all(
                isinstance(v, str) for v in value
            ):
                raise RuleValidationError(
                    f"Rule '{rule_name}': '{key}' must be a string or list of strings."
                )
            compiled[key] = [v.lower() for v in value]
        elif key in {"has_attachment", "is_unread"}:
            if not isinstance(value, bool):
                raise RuleValidationError(
                    f"Rule '{rule_name}': '{key}' must be true or false."
                )
            compiled[key] = value
        else:  # older_than, newer_than, label_is
            if not isinstance(value, str):
                raise RuleValidationError(
                    f"Rule '{rule_name}': '{key}' must be a string."
                )
            compiled[key] = value
    return compiled


def _parse_match(raw: Any, rule_name: str) -> MatchSpec:
    if not isinstance(raw, dict):
        raise RuleValidationError(f"Rule '{rule_name}': 'match' must be a mapping.")
    any_of_raw = raw.get("any_of")
    flat = {k: v for k, v in raw.items() if k != "any_of"}
    conditions = _compile_conditions(flat, rule_name)
    any_of = None
    if any_of_raw is not None:
        if not isinstance(any_of_raw, dict):
            raise RuleValidationError(
                f"Rule '{rule_name}': 'any_of' must be a mapping of conditions."
            )
        any_of = _compile_conditions(any_of_raw, rule_name)
    spec = MatchSpec(conditions=conditions, any_of=any_of)
    if spec.is_empty():
        raise RuleValidationError(
            f"Rule '{rule_name}': match has no conditions (would match everything)."
        )
    return spec


def _parse_actions(raw: Any, rule_name: str) -> list[Action]:
    if not isinstance(raw, list) or not raw:
        raise RuleValidationError(
            f"Rule '{rule_name}': 'actions' must be a non-empty list."
        )
    actions: list[Action] = []
    for item in raw:
        if not isinstance(item, dict) or len(item) != 1:
            raise RuleValidationError(
                f"Rule '{rule_name}': each action must be a single-key mapping, "
                f"got {item!r}."
            )
        ((kind, value),) = item.items()
        if kind not in VALID_ACTION_KEYS:
            raise RuleValidationError(
                f"Rule '{rule_name}': unknown action '{kind}'. "
                f"Valid actions: {sorted(VALID_ACTION_KEYS)}"
            )
        if kind in _BOOL_ACTIONS and not isinstance(value, bool):
            raise RuleValidationError(
                f"Rule '{rule_name}': action '{kind}' must be true or false."
            )
        if kind in {"add_label", "remove_label", "forward_to"} and not isinstance(
            value, str
        ):
            raise RuleValidationError(
                f"Rule '{rule_name}': action '{kind}' must be a string value."
            )
        actions.append(Action(kind=kind, value=value))
    return actions


def parse_ruleset(data: dict[str, Any]) -> RuleSet:
    """Parse an already-loaded dict (used directly in tests)."""
    if not isinstance(data, dict):
        raise RuleValidationError("Top-level rules document must be a mapping.")

    settings_raw = data.get("settings") or {}
    if not isinstance(settings_raw, dict):
        raise RuleValidationError("'settings' must be a mapping.")
    settings = Settings(
        stop_on_first_match=bool(settings_raw.get("stop_on_first_match", False)),
        default_query=str(settings_raw.get("default_query", "newer_than:7d")),
    )

    rules_raw = data.get("rules")
    if not isinstance(rules_raw, list) or not rules_raw:
        raise RuleValidationError("'rules' must be a non-empty list.")

    rules: list[Rule] = []
    seen_names: set[str] = set()
    for idx, item in enumerate(rules_raw):
        if not isinstance(item, dict):
            raise RuleValidationError(f"Rule #{idx + 1} must be a mapping.")
        name = item.get("name")
        if not name or not isinstance(name, str):
            raise RuleValidationError(f"Rule #{idx + 1} is missing a string 'name'.")
        if name in seen_names:
            raise RuleValidationError(f"Duplicate rule name: '{name}'.")
        seen_names.add(name)
        match = _parse_match(item.get("match"), name)
        actions = _parse_actions(item.get("actions"), name)
        rules.append(Rule(name=name, match=match, actions=actions))

    return RuleSet(settings=settings, rules=rules)


def load_ruleset(path: str) -> RuleSet:
    """Load a rules file from disk and validate it."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = yaml.safe_load(handle)
    except FileNotFoundError as exc:
        raise RuleValidationError(f"Rules file not found: {path}") from exc
    except yaml.YAMLError as exc:
        raise RuleValidationError(f"Could not parse YAML in {path}: {exc}") from exc
    return parse_ruleset(data or {})
