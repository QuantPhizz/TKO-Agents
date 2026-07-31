"""Pure matching logic: does a message satisfy a rule's conditions?

No I/O happens here. A "message" is a normalised dict produced by
gmail_client.normalize_message(), so this module is trivially unit-testable.

Normalised message shape:
    {
        "id": str,
        "from": str,           # lower-cased sender header
        "to": str,             # lower-cased recipient header
        "subject": str,        # subject header (original case)
        "body": str,           # plain-text body (may be empty)
        "has_attachment": bool,
        "is_unread": bool,
        "labels": list[str],   # label names currently on the message
    }
"""

from __future__ import annotations

from typing import Any

from .rules import MatchSpec, Rule


def _text_contains(haystack: str, needles: list[str]) -> bool:
    hay = (haystack or "").lower()
    return any(needle in hay for needle in needles)


def _eval_condition(key: str, value: Any, message: dict[str, Any]) -> bool:
    if key == "from_contains":
        return _text_contains(message.get("from", ""), value)
    if key == "to_contains":
        return _text_contains(message.get("to", ""), value)
    if key == "subject_contains":
        return _text_contains(message.get("subject", ""), value)
    if key == "body_contains":
        return _text_contains(message.get("body", ""), value)
    if key == "from_matches":
        return bool(value.search(message.get("from", "")))
    if key == "subject_matches":
        return bool(value.search(message.get("subject", "")))
    if key == "has_attachment":
        return bool(message.get("has_attachment", False)) == value
    if key == "is_unread":
        return bool(message.get("is_unread", False)) == value
    if key == "label_is":
        return value in message.get("labels", [])
    # older_than / newer_than are applied via the Gmail server-side query, not
    # re-evaluated client-side; treat as pass here.
    if key in {"older_than", "newer_than"}:
        return True
    raise ValueError(f"Unhandled match key: {key}")


def _eval_conditions_all(conditions: dict[str, Any], message: dict[str, Any]) -> bool:
    return all(_eval_condition(k, v, message) for k, v in conditions.items())


def _eval_conditions_any(conditions: dict[str, Any], message: dict[str, Any]) -> bool:
    return any(_eval_condition(k, v, message) for k, v in conditions.items())


def matches(spec: MatchSpec, message: dict[str, Any]) -> bool:
    """Return True if the message satisfies the match spec.

    Top-level conditions are ANDed together. The optional `any_of` block is ORed
    internally and must also pass (i.e. AND-of-(all top-level)-and-(any of any_of)).
    """
    if spec.conditions and not _eval_conditions_all(spec.conditions, message):
        return False
    if spec.any_of is not None and not _eval_conditions_any(spec.any_of, message):
        return False
    return True


def matching_rules(
    rules: list[Rule], message: dict[str, Any], stop_on_first_match: bool
) -> list[Rule]:
    """Return the rules that match a message, honouring stop_on_first_match."""
    hits: list[Rule] = []
    for rule in rules:
        if matches(rule.match, message):
            hits.append(rule)
            if stop_on_first_match:
                break
    return hits
