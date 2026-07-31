"""Translate rule actions into concrete Gmail label/state changes.

`plan_actions` is a pure function: given the actions from matching rules and the
current message state, it returns a normalised plan (which labels to add/remove,
whether to trash, etc.) WITHOUT touching Gmail. `apply_plan` executes a plan via
the GmailClient. This split keeps planning testable and makes dry-run trivial:
build the plan, print it, and simply skip apply_plan.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .rules import Action

_SYSTEM_UNREAD = "UNREAD"
_SYSTEM_STARRED = "STARRED"
_SYSTEM_INBOX = "INBOX"


@dataclass
class ActionPlan:
    """Resolved, deduplicated set of changes for a single message."""

    message_id: str
    add_labels: set[str] = field(default_factory=set)  # label names
    remove_labels: set[str] = field(default_factory=set)  # label names
    add_system: set[str] = field(default_factory=set)  # e.g. STARRED
    remove_system: set[str] = field(default_factory=set)  # e.g. UNREAD, INBOX
    trash: bool = False
    permanent_delete: bool = False
    forward_to: list[str] = field(default_factory=list)

    def is_noop(self, message: dict[str, Any]) -> bool:
        """True if applying this plan would change nothing (idempotency check)."""
        if self.trash or self.permanent_delete or self.forward_to:
            return False
        current_labels = set(message.get("labels", []))
        current_system = set(message.get("label_ids", []))
        would_add = (self.add_labels - current_labels) or (
            self.add_system - current_system
        )
        would_remove = (self.remove_labels & current_labels) or (
            self.remove_system & current_system
        )
        return not (would_add or would_remove)

    def describe(self) -> str:
        parts: list[str] = []
        if self.permanent_delete:
            return "PERMANENTLY DELETE"
        if self.trash:
            parts.append("trash")
        for lbl in sorted(self.add_labels):
            parts.append(f"+label:{lbl}")
        for lbl in sorted(self.remove_labels):
            parts.append(f"-label:{lbl}")
        if _SYSTEM_STARRED in self.add_system:
            parts.append("star")
        if _SYSTEM_STARRED in self.remove_system:
            parts.append("unstar")
        if _SYSTEM_UNREAD in self.remove_system:
            parts.append("mark-read")
        if _SYSTEM_UNREAD in self.add_system:
            parts.append("mark-unread")
        if _SYSTEM_INBOX in self.remove_system:
            parts.append("archive")
        for addr in self.forward_to:
            parts.append(f"forward->{addr}")
        return ", ".join(parts) if parts else "no-op"


def plan_actions(
    message_id: str, actions: list[Action], *, allow_permanent_delete: bool
) -> ActionPlan:
    """Fold an ordered list of actions into a single deduplicated plan."""
    plan = ActionPlan(message_id=message_id)
    for action in actions:
        kind, value = action.kind, action.value
        if kind == "add_label":
            plan.add_labels.add(value)
            plan.remove_labels.discard(value)
        elif kind == "remove_label":
            plan.remove_labels.add(value)
            plan.add_labels.discard(value)
        elif kind == "mark_read" and value:
            plan.remove_system.add(_SYSTEM_UNREAD)
            plan.add_system.discard(_SYSTEM_UNREAD)
        elif kind == "mark_unread" and value:
            plan.add_system.add(_SYSTEM_UNREAD)
            plan.remove_system.discard(_SYSTEM_UNREAD)
        elif kind == "star" and value:
            plan.add_system.add(_SYSTEM_STARRED)
            plan.remove_system.discard(_SYSTEM_STARRED)
        elif kind == "unstar" and value:
            plan.remove_system.add(_SYSTEM_STARRED)
            plan.add_system.discard(_SYSTEM_STARRED)
        elif kind == "archive" and value:
            plan.remove_system.add(_SYSTEM_INBOX)
        elif kind == "trash" and value:
            plan.trash = True
        elif kind == "forward_to":
            if value not in plan.forward_to:
                plan.forward_to.append(value)
        elif kind == "permanent_delete" and value:
            if not allow_permanent_delete:
                raise PermissionError(
                    "Rule requests permanent_delete but it is not enabled. "
                    "Pass --allow-permanent-delete to opt in."
                )
            plan.permanent_delete = True
    return plan


def apply_plan(client: Any, plan: ActionPlan) -> None:
    """Execute a plan against Gmail. Order: forward, labels/state, then trash/delete."""
    if plan.permanent_delete:
        client.delete_message(plan.message_id)
        return

    add_ids: list[str] = []
    remove_ids: list[str] = []
    for name in plan.add_labels:
        add_ids.append(client.ensure_label(name))
    for name in plan.remove_labels:
        lid = client.label_id(name)
        if lid:
            remove_ids.append(lid)
    add_ids.extend(plan.add_system)
    remove_ids.extend(plan.remove_system)

    if add_ids or remove_ids:
        client.modify_message(plan.message_id, add_ids, remove_ids)

    if plan.trash:
        client.trash_message(plan.message_id)
