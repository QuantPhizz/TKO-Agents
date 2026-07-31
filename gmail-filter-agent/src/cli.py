"""Command-line entrypoint for the Gmail Filter Agent.

Commands:
    auth          Run the OAuth consent flow (interactive, one-time).
    validate      Load and validate the rules file; no Gmail calls.
    list-labels   Print all labels in the account.
    run           Scan the inbox and report (dry-run) or apply (--apply) actions.

Run with: python -m src.cli <command> [options]
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

from dotenv import load_dotenv

from .rules import RuleValidationError, load_ruleset

load_dotenv()


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def _configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )


def _build_client(args: argparse.Namespace, *, allow_interactive: bool):
    # Imported lazily so `validate` works without Google libs installed/configured.
    from .auth import get_credentials
    from .gmail_client import GmailClient

    creds = get_credentials(
        client_secret_path=_env("GMAIL_CLIENT_SECRET", "client_secret.json"),
        token_path=_env("GMAIL_TOKEN_PATH", "token.json"),
        allow_interactive=allow_interactive,
    )
    return GmailClient.from_credentials(creds)


def cmd_auth(args: argparse.Namespace) -> int:
    from .auth import get_credentials

    get_credentials(
        client_secret_path=_env("GMAIL_CLIENT_SECRET", "client_secret.json"),
        token_path=_env("GMAIL_TOKEN_PATH", "token.json"),
        allow_interactive=True,
    )
    print("Authorised. Token saved to", _env("GMAIL_TOKEN_PATH", "token.json"))
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    path = args.rules or _env("GMAIL_RULES_PATH", "rules.yaml")
    try:
        ruleset = load_ruleset(path)
    except RuleValidationError as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 1
    print(f"OK: {path} — {len(ruleset.rules)} rule(s) loaded.")
    for rule in ruleset.rules:
        print(f"  - {rule.name} ({len(rule.actions)} action(s))")
    return 0


def cmd_list_labels(args: argparse.Namespace) -> int:
    client = _build_client(args, allow_interactive=True)
    for name in client.list_labels():
        print(name)
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    from .engine import format_plan_table, run

    path = args.rules or _env("GMAIL_RULES_PATH", "rules.yaml")
    try:
        ruleset = load_ruleset(path)
    except RuleValidationError as exc:
        print(f"INVALID rules: {exc}", file=sys.stderr)
        return 1

    max_actions = int(_env("MAX_ACTIONS_PER_RUN", "500"))
    # Unattended runs (scheduled) should not open a browser; --apply implies a
    # token must already exist.
    client = _build_client(args, allow_interactive=not args.apply)

    summary = run(
        client,
        ruleset,
        apply=args.apply,
        max_actions=max_actions,
        allow_permanent_delete=args.allow_permanent_delete,
        query_override=args.query,
    )
    print(format_plan_table(summary, applied=args.apply))
    print()
    print(summary.as_text())
    if not args.apply:
        print("\n(dry-run: nothing was changed. Re-run with --apply to execute.)")
    return 1 if summary.errors else 0


def build_parser() -> argparse.ArgumentParser:
    # Shared options usable both before AND after the subcommand.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-v", "--verbose", action="store_true", help="Debug logging.")
    common.add_argument(
        "--rules",
        help="Path to rules file (default: env GMAIL_RULES_PATH or rules.yaml).",
    )

    parser = argparse.ArgumentParser(
        prog="gmail-filter-agent",
        description="Automated, rule-based Gmail filtering.",
        parents=[common],
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser(
        "auth", parents=[common], help="Run the one-time OAuth consent flow."
    )
    sub.add_parser(
        "validate", parents=[common], help="Validate the rules file (no Gmail calls)."
    )
    sub.add_parser(
        "list-labels", parents=[common], help="List all labels in the account."
    )

    run_p = sub.add_parser(
        "run", parents=[common], help="Scan and report (dry-run) or apply actions."
    )
    run_p.add_argument(
        "--apply",
        action="store_true",
        help="Actually apply actions. Without this flag, run is a safe dry-run.",
    )
    run_p.add_argument(
        "--allow-permanent-delete",
        action="store_true",
        help="Permit rules with permanent_delete. Irreversible. Off by default.",
    )
    run_p.add_argument("--query", help="Override the ruleset's default Gmail query.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _configure_logging(args.verbose)

    handlers = {
        "auth": cmd_auth,
        "validate": cmd_validate,
        "list-labels": cmd_list_labels,
        "run": cmd_run,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
