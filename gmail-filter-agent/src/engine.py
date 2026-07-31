"""Orchestration: fetch -> match -> plan -> (report | apply) -> summarise."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from .actions import apply_plan, plan_actions
from .matcher import matching_rules
from .rules import Rule, RuleSet

logger = logging.getLogger(__name__)


@dataclass
class RunSummary:
    scanned: int = 0
    matched: int = 0
    applied: int = 0
    skipped_noop: int = 0
    errors: int = 0
    forwards_skipped: int = 0
    plans: list[tuple[str, str, str]] = field(default_factory=list)
    # (message_id, subject, plan description)

    def as_text(self) -> str:
        lines = [
            "Run summary:",
            f"  scanned:        {self.scanned}",
            f"  matched:        {self.matched}",
            f"  applied:        {self.applied}",
            f"  skipped(no-op): {self.skipped_noop}",
            f"  errors:         {self.errors}",
        ]
        if self.forwards_skipped:
            lines.append(
                f"  forwards NOT sent: {self.forwards_skipped} "
                "(forwarding needs gmail.send scope; preview only in v1)"
            )
        return "\n".join(lines)


def _needs_body(ruleset: RuleSet) -> bool:
    """Only fetch full message bodies if a rule actually inspects the body."""
    for rule in ruleset.rules:
        for spec in (rule.match.conditions, rule.match.any_of or {}):
            if "body_contains" in spec:
                return True
    return False


def _combined_actions(rules: list[Rule]) -> list:
    actions: list = []
    for rule in rules:
        actions.extend(rule.actions)
    return actions


def run(
    client: Any,
    ruleset: RuleSet,
    *,
    apply: bool,
    max_actions: int,
    allow_permanent_delete: bool = False,
    query_override: str | None = None,
) -> RunSummary:
    """Execute one filtering pass.

    Args:
        client: A GmailClient (or a test double with the same interface).
        ruleset: Parsed, validated rules.
        apply: If False (default caller behaviour), plan and report only — no
            mutations. If True, apply plans to Gmail.
        max_actions: Hard cap on messages scanned/acted on this run.
        allow_permanent_delete: Opt-in gate for permanent deletion.
        query_override: If set, replaces the ruleset's default_query.
    """
    summary = RunSummary()
    include_body = _needs_body(ruleset)
    query = query_override or ruleset.settings.default_query

    message_ids = client.search_message_ids(query, max_actions)
    logger.info("Query '%s' returned %d message(s).", query, len(message_ids))

    for message_id in message_ids:
        summary.scanned += 1
        try:
            message = client.get_message(message_id, include_body=include_body)
            hits = matching_rules(
                ruleset.rules, message, ruleset.settings.stop_on_first_match
            )
            if not hits:
                continue
            summary.matched += 1

            plan = plan_actions(
                message_id,
                _combined_actions(hits),
                allow_permanent_delete=allow_permanent_delete,
            )
            subject = message.get("subject", "")[:60]
            summary.plans.append((message_id, subject, plan.describe()))

            if plan.forward_to:
                summary.forwards_skipped += 1

            if plan.is_noop(message):
                summary.skipped_noop += 1
                logger.debug("No-op for %s (%s)", message_id, subject)
                continue

            if apply:
                apply_plan(client, plan)
                summary.applied += 1
                logger.info("Applied [%s] to '%s'", plan.describe(), subject)
            else:
                logger.info(
                    "DRY-RUN [%s] would apply to '%s'", plan.describe(), subject
                )
        except PermissionError:
            raise
        except Exception as exc:  # noqa: BLE001 - collect and continue
            summary.errors += 1
            logger.error("Error processing %s: %s", message_id, exc)

    return summary


def format_plan_table(summary: RunSummary, *, applied: bool) -> str:
    """Human-readable per-message table for CLI output."""
    if not summary.plans:
        return "No messages matched any rule."
    verb = "APPLIED" if applied else "WOULD APPLY"
    lines = [f"{verb}:"]
    for _mid, subject, desc in summary.plans:
        subject_display = subject or "(no subject)"
        lines.append(f"  - {subject_display:<62} {desc}")
    return "\n".join(lines)
