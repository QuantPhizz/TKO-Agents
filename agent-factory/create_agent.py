#!/usr/bin/env python3
"""create_agent.py — scaffold a new AGENTS.md-driven automation agent.

This generates the same project shape used by gmail-filter-agent: an AGENTS.md
build spec plus a runnable Python skeleton built around the
rules -> match -> act pipeline, with a safe dry-run-by-default engine and a
strict YAML rules validator.

Usage:
    python create_agent.py <agent-name> [--dir DEST] [--description "..."]

Example:
    python create_agent.py slack-digest-agent --description "Summarise Slack channels"

The result is a self-contained folder <DEST>/<agent-name>/ that:
  - passes `python -m src.cli validate` immediately, and
  - passes `pytest` immediately,
so you have a green starting point before writing any domain logic.

Cross-platform: works on macOS, Linux, and Windows (Python 3.11+).
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# Templates use the %%TOKEN%% convention (not str.format) so the Python code in
# the templates can contain braces freely.
TOKEN_NAME = "%%AGENT_NAME%%"
TOKEN_SLUG = "%%AGENT_SLUG%%"
TOKEN_MODULE = "%%AGENT_MODULE%%"
TOKEN_DESC = "%%AGENT_DESC%%"


def render(text: str, ctx: dict[str, str]) -> str:
    for token, value in ctx.items():
        text = text.replace(token, value)
    return text


# --------------------------------------------------------------------------- #
# Templates
# --------------------------------------------------------------------------- #

AGENTS_MD = """# AGENTS.md — %%AGENT_NAME%%

> Purpose of this file: instruct an AI coding agent how to build, extend, and
> maintain **%%AGENT_DESC%%**. Read this file fully before writing any code.
> Follow it exactly. When a decision is not covered here, prefer the simplest,
> safest, most reversible option and note it.
>
> **Portability:** `AGENTS.md` is the cross-tool standard most coding agents
> auto-detect. Copy/rename it if your tool needs a different name: `CLAUDE.md`
> (Claude Code), `.cursorrules` (Cursor), `.github/copilot-instructions.md`.

---

## 1. MISSION

Build a small, dependable automation agent that reads inputs, classifies them
against user-defined rules, and takes actions — safely, idempotently, and on a
schedule.

Non-goals (do NOT build unless explicitly asked): a UI, ML/LLM classification
(keep v1 deterministic and rule-based), or any destructive action without a
dry-run + explicit opt-in.

## 2. TECH STACK (locked for v1)

- Language: Python 3.11+
- Config: YAML (`rules.yaml`) for rules; `.env` for paths/toggles
- CLI: `argparse` (stdlib)
- Testing: `pytest` with all external I/O mocked
- Lint/format: `ruff` + `black`

## 3. PROJECT STRUCTURE

```
%%AGENT_SLUG%%/
├── AGENTS.md
├── README.md
├── requirements.txt
├── pyproject.toml
├── .env.example
├── .gitignore
├── rules.example.yaml
├── src/
│   ├── __init__.py
│   ├── rules.py      # load + validate rules.yaml into typed objects
│   ├── matcher.py    # PURE functions: does input X match rule Y?
│   ├── engine.py     # orchestration: fetch -> match -> act -> report
│   └── cli.py        # argparse entrypoint (validate, run)
└── tests/
    ├── conftest.py
    ├── test_rules.py
    └── test_matcher.py
```

Entrypoint: `python -m src.cli` (expose at least `validate` and `run`).

## 4. SECRETS & SAFETY (NON-NEGOTIABLE)

1. Never commit credentials. `.gitignore` ignores `.env`, tokens, and secrets.
2. `.env.example` documents every variable with placeholder values only.
3. **Dry-run is the default.** The engine changes nothing unless `--apply` is
   passed. Preview prints exactly what would happen.
4. Never perform destructive/irreversible actions by default. Gate them behind
   both a rule flag AND an explicit CLI flag.
5. Idempotency: re-running on the same state must not duplicate work.
6. Respect rate limits: back off on transient errors; cap actions per run.

## 5. RULES FORMAT

Rules evaluate top-to-bottom. Each rule has `match` conditions (AND by default;
support `any_of` for OR) and an ordered list of `actions`.

```yaml
settings:
  stop_on_first_match: false
rules:
  - name: "Example rule"
    match:
      text_contains: ["keyword"]
    actions:
      - tag: "Example"
```

Implement the match keys and actions your domain needs. Keep `matcher.py` pure
(no I/O) so it is trivially unit-testable.

## 6. VALIDATION (fail fast, fail loud)

- On startup, load and validate `rules.yaml` before doing any real work.
- Reject unknown match/action keys, bad regexes, and empty rules with a clear,
  rule-named message. `validate` exits 0/1 without side effects.

## 7. BUILD ORDER

1. Scaffold structure, requirements, .gitignore, .env.example (done by generator).
2. `rules.py` + `test_rules.py` (validate first, TDD).
3. `matcher.py` + `test_matcher.py` (pure logic, TDD).
4. Domain client/adapter for the external system (mock it in tests).
5. `engine.py` (dry-run first, then `--apply`).
6. `cli.py` wiring.
7. Run ruff + black + pytest (all green, with shown output). Then stop and ask
   before enabling any schedule or live `--apply`.

## 8. DEFINITION OF DONE

- [ ] `python -m src.cli validate` passes on `rules.example.yaml`.
- [ ] `python -m src.cli run` (dry-run) reports a plan and changes nothing.
- [ ] `--apply` executes actions and is idempotent on re-run.
- [ ] No secrets tracked by git; `.gitignore` verified.
- [ ] `ruff`, `black --check`, `pytest` all green (with shown output).
- [ ] `README.md` lets a new user go from zero to first run.
"""

README_MD = """# %%AGENT_NAME%%

%%AGENT_DESC%%.

Rule-based automation agent. Define rules in `rules.yaml`, then run the tool
(or schedule it) to act on matching inputs. **Safe by default:** it previews
changes unless you pass `--apply`.

> Scaffolded from `agent-factory/create_agent.py`. Read `AGENTS.md` for the full
> build spec, then implement the domain logic marked with `TODO`.

## Quick start

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp rules.example.yaml rules.yaml   # Windows: copy rules.example.yaml rules.yaml
python -m src.cli validate
python -m src.cli run              # dry-run, changes nothing
python -m src.cli run --apply      # applies actions
```

## Commands

| Command | What it does |
|---|---|
| `python -m src.cli validate` | Load and validate `rules.yaml`. No side effects. |
| `python -m src.cli run` | Dry-run: show what would happen. Changes nothing. |
| `python -m src.cli run --apply` | Apply actions. |

## Development

```bash
pip install -r requirements.txt ruff black
ruff check src tests
black --check src tests
pytest
```
"""

GITIGNORE = """# Secrets — never commit these
.env
*.token
token.json
client_secret*.json

# Python
__pycache__/
*.pyc
.venv/
.pytest_cache/
.ruff_cache/

# Local rules / logs
rules.yaml
run.log
*.log

# OS
.DS_Store
Thumbs.db
"""

ENV_EXAMPLE = """# Copy this file to .env and adjust. Never commit real secrets.
%%AGENT_MODULE%%_RULES_PATH=rules.yaml
MAX_ACTIONS_PER_RUN=500
"""

REQUIREMENTS = """PyYAML>=6.0
python-dotenv>=1.0
pytest>=8.0
"""

PYPROJECT = """[project]
name = "%%AGENT_SLUG%%"
version = "0.1.0"
description = "%%AGENT_DESC%%"
requires-python = ">=3.11"

[tool.black]
line-length = 88
target-version = ["py311"]

[tool.ruff]
line-length = 88
target-version = "py311"

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B"]
ignore = ["E501"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-q"
"""

RULES_EXAMPLE = """# Copy this file to rules.yaml and edit for your use case.
# Rules evaluate top-to-bottom. Within a rule, all match keys must pass (AND),
# unless nested under `any_of` (OR). Actions run in the order listed.

settings:
  stop_on_first_match: false

rules:
  - name: "Example: tag keyword hits"
    match:
      text_contains: ["important", "urgent"]
    actions:
      - tag: "FollowUp"

  - name: "Example: regex on title"
    match:
      title_matches: ".*(invoice|receipt).*"
    actions:
      - tag: "Finance"
"""

INIT_PY = '''"""%%AGENT_NAME%% — rule-based automation agent."""

__version__ = "0.1.0"
'''

RULES_PY = '''"""Load and validate rules from YAML into typed objects.

Performs NO external I/O. Validation is strict: unknown keys, bad regexes, and
empty matches are hard errors so problems surface before any real work happens.

TODO: extend VALID_MATCH_KEYS / VALID_ACTION_KEYS for your domain.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import yaml

VALID_MATCH_KEYS = {"text_contains", "title_contains", "title_matches", "any_of"}
VALID_ACTION_KEYS = {"tag"}

_REGEX_KEYS = {"title_matches"}
_LIST_KEYS = {"text_contains", "title_contains"}


class RuleValidationError(Exception):
    """Raised when a rules file is structurally invalid."""


@dataclass
class MatchSpec:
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


@dataclass
class RuleSet:
    settings: Settings
    rules: list[Rule]


def _compile_conditions(raw: dict[str, Any], rule_name: str) -> dict[str, Any]:
    compiled: dict[str, Any] = {}
    for key, value in raw.items():
        if key == "any_of":
            raise RuleValidationError(
                f"Rule '{rule_name}': 'any_of' cannot nest inside 'any_of'."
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
        else:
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
                f"Rule '{rule_name}': each action must be a single-key mapping."
            )
        ((kind, value),) = item.items()
        if kind not in VALID_ACTION_KEYS:
            raise RuleValidationError(
                f"Rule '{rule_name}': unknown action '{kind}'. "
                f"Valid actions: {sorted(VALID_ACTION_KEYS)}"
            )
        actions.append(Action(kind=kind, value=value))
    return actions


def parse_ruleset(data: dict[str, Any]) -> RuleSet:
    if not isinstance(data, dict):
        raise RuleValidationError("Top-level rules document must be a mapping.")
    settings_raw = data.get("settings") or {}
    if not isinstance(settings_raw, dict):
        raise RuleValidationError("'settings' must be a mapping.")
    settings = Settings(
        stop_on_first_match=bool(settings_raw.get("stop_on_first_match", False))
    )
    rules_raw = data.get("rules")
    if not isinstance(rules_raw, list) or not rules_raw:
        raise RuleValidationError("'rules' must be a non-empty list.")
    rules: list[Rule] = []
    seen: set[str] = set()
    for idx, item in enumerate(rules_raw):
        if not isinstance(item, dict):
            raise RuleValidationError(f"Rule #{idx + 1} must be a mapping.")
        name = item.get("name")
        if not name or not isinstance(name, str):
            raise RuleValidationError(f"Rule #{idx + 1} is missing a string 'name'.")
        if name in seen:
            raise RuleValidationError(f"Duplicate rule name: '{name}'.")
        seen.add(name)
        rules.append(
            Rule(
                name=name,
                match=_parse_match(item.get("match"), name),
                actions=_parse_actions(item.get("actions"), name),
            )
        )
    return RuleSet(settings=settings, rules=rules)


def load_ruleset(path: str) -> RuleSet:
    try:
        with open(path, encoding="utf-8") as handle:
            data = yaml.safe_load(handle)
    except FileNotFoundError as exc:
        raise RuleValidationError(f"Rules file not found: {path}") from exc
    except yaml.YAMLError as exc:
        raise RuleValidationError(f"Could not parse YAML in {path}: {exc}") from exc
    return parse_ruleset(data or {})
'''

MATCHER_PY = '''"""Pure matching logic: does an item satisfy a rule's conditions?

No I/O here. An "item" is a normalised dict your engine produces, e.g.:
    {"id": str, "title": str, "text": str}

TODO: add the match keys your domain needs, mirroring rules.VALID_MATCH_KEYS.
"""

from __future__ import annotations

from typing import Any

from .rules import MatchSpec, Rule


def _text_contains(haystack: str, needles: list[str]) -> bool:
    hay = (haystack or "").lower()
    return any(n in hay for n in needles)


def _eval_condition(key: str, value: Any, item: dict[str, Any]) -> bool:
    if key == "text_contains":
        return _text_contains(item.get("text", ""), value)
    if key == "title_contains":
        return _text_contains(item.get("title", ""), value)
    if key == "title_matches":
        return bool(value.search(item.get("title", "")))
    raise ValueError(f"Unhandled match key: {key}")


def matches(spec: MatchSpec, item: dict[str, Any]) -> bool:
    if spec.conditions and not all(
        _eval_condition(k, v, item) for k, v in spec.conditions.items()
    ):
        return False
    if spec.any_of is not None and not any(
        _eval_condition(k, v, item) for k, v in spec.any_of.items()
    ):
        return False
    return True


def matching_rules(
    rules: list[Rule], item: dict[str, Any], stop_on_first_match: bool
) -> list[Rule]:
    hits: list[Rule] = []
    for rule in rules:
        if matches(rule.match, item):
            hits.append(rule)
            if stop_on_first_match:
                break
    return hits
'''

ENGINE_PY = '''"""Orchestration: fetch -> match -> plan -> (report | apply) -> summarise.

TODO: replace `fetch_items` and `apply_action` with your domain adapter. Keep
dry-run the default and never mutate anything unless `apply=True`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .matcher import matching_rules
from .rules import RuleSet


@dataclass
class RunSummary:
    scanned: int = 0
    matched: int = 0
    applied: int = 0
    plans: list[tuple[str, str]] = field(default_factory=list)

    def as_text(self) -> str:
        return f"scanned={self.scanned} matched={self.matched} applied={self.applied}"


def fetch_items() -> list[dict[str, Any]]:
    """TODO: return the items to evaluate from your source system."""
    return []


def apply_action(item: dict[str, Any], action_kind: str, action_value: Any) -> None:
    """TODO: perform the real side effect for one action."""
    raise NotImplementedError("Implement apply_action for your domain.")


def run(ruleset: RuleSet, *, apply: bool) -> RunSummary:
    summary = RunSummary()
    for item in fetch_items():
        summary.scanned += 1
        hits = matching_rules(ruleset.rules, item, ruleset.settings.stop_on_first_match)
        if not hits:
            continue
        summary.matched += 1
        actions = [a for rule in hits for a in rule.actions]
        desc = ", ".join(f"{a.kind}:{a.value}" for a in actions)
        summary.plans.append((item.get("id", "?"), desc))
        if apply:
            for a in actions:
                apply_action(item, a.kind, a.value)
            summary.applied += 1
    return summary
'''

CLI_PY = '''"""Command-line entrypoint for %%AGENT_NAME%%.

Commands:
    validate   Load and validate the rules file; no side effects.
    run        Report (dry-run) or apply (--apply) actions.
"""

from __future__ import annotations

import argparse
import os
import sys

from dotenv import load_dotenv

from .rules import RuleValidationError, load_ruleset

load_dotenv()


def _rules_path(args: argparse.Namespace) -> str:
    return args.rules or os.environ.get("%%AGENT_MODULE%%_RULES_PATH", "rules.yaml")


def cmd_validate(args: argparse.Namespace) -> int:
    try:
        ruleset = load_ruleset(_rules_path(args))
    except RuleValidationError as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 1
    print(f"OK: {len(ruleset.rules)} rule(s) loaded.")
    for rule in ruleset.rules:
        print(f"  - {rule.name} ({len(rule.actions)} action(s))")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    from .engine import run

    try:
        ruleset = load_ruleset(_rules_path(args))
    except RuleValidationError as exc:
        print(f"INVALID rules: {exc}", file=sys.stderr)
        return 1
    summary = run(ruleset, apply=args.apply)
    for item_id, desc in summary.plans:
        verb = "APPLIED" if args.apply else "WOULD APPLY"
        print(f"{verb} [{desc}] to {item_id}")
    print(summary.as_text())
    if not args.apply:
        print("(dry-run: nothing changed. Re-run with --apply to execute.)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--rules", help="Path to rules file (default: rules.yaml).")
    parser = argparse.ArgumentParser(
        prog="%%AGENT_SLUG%%",
        description="Rule-based automation agent.",
        parents=[common],
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate", parents=[common], help="Validate the rules file.")
    run_p = sub.add_parser("run", parents=[common], help="Report or apply actions.")
    run_p.add_argument(
        "--apply",
        action="store_true",
        help="Apply actions. Without this flag, run is a safe dry-run.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return {"validate": cmd_validate, "run": cmd_run}[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
'''

CONFTEST_PY = """import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
"""

TEST_RULES_PY = """from __future__ import annotations

import pytest

from src.rules import RuleValidationError, parse_ruleset


def test_valid_ruleset_loads():
    rs = parse_ruleset(
        {
            "rules": [
                {
                    "name": "r",
                    "match": {"text_contains": ["x"]},
                    "actions": [{"tag": "T"}],
                }
            ]
        }
    )
    assert len(rs.rules) == 1
    assert rs.rules[0].actions[0].kind == "tag"


def test_unknown_match_key_rejected():
    with pytest.raises(RuleValidationError, match="unknown match key"):
        parse_ruleset(
            {"rules": [{"name": "r", "match": {"bogus": 1}, "actions": [{"tag": "T"}]}]}
        )


def test_empty_match_rejected():
    with pytest.raises(RuleValidationError, match="no conditions"):
        parse_ruleset(
            {"rules": [{"name": "r", "match": {}, "actions": [{"tag": "T"}]}]}
        )


def test_no_rules_rejected():
    with pytest.raises(RuleValidationError, match="non-empty list"):
        parse_ruleset({"rules": []})
"""

TEST_MATCHER_PY = """from __future__ import annotations

from src.matcher import matches
from src.rules import parse_ruleset


def _spec(match):
    rs = parse_ruleset(
        {"rules": [{"name": "r", "match": match, "actions": [{"tag": "T"}]}]}
    )
    return rs.rules[0].match


def test_text_contains():
    spec = _spec({"text_contains": ["urgent"]})
    assert matches(spec, {"text": "This is URGENT"})
    assert not matches(spec, {"text": "calm"})


def test_title_matches_regex():
    spec = _spec({"title_matches": ".*(invoice|receipt).*"})
    assert matches(spec, {"title": "Your Invoice"})
    assert not matches(spec, {"title": "hello"})


def test_any_of_or_semantics():
    spec = _spec({"any_of": {"text_contains": ["a"], "title_contains": ["b"]}})
    assert matches(spec, {"text": "has a", "title": ""})
    assert matches(spec, {"text": "", "title": "has b"})
    assert not matches(spec, {"text": "", "title": ""})
"""


FILES: dict[str, str] = {
    "AGENTS.md": AGENTS_MD,
    "README.md": README_MD,
    ".gitignore": GITIGNORE,
    ".env.example": ENV_EXAMPLE,
    "requirements.txt": REQUIREMENTS,
    "pyproject.toml": PYPROJECT,
    "rules.example.yaml": RULES_EXAMPLE,
    "src/__init__.py": INIT_PY,
    "src/rules.py": RULES_PY,
    "src/matcher.py": MATCHER_PY,
    "src/engine.py": ENGINE_PY,
    "src/cli.py": CLI_PY,
    "tests/conftest.py": CONFTEST_PY,
    "tests/test_rules.py": TEST_RULES_PY,
    "tests/test_matcher.py": TEST_MATCHER_PY,
}


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", name.strip().lower()).strip("-")
    if not slug:
        raise ValueError("Agent name produced an empty slug.")
    return slug


def build_context(name: str, description: str | None) -> dict[str, str]:
    slug = slugify(name)
    module = re.sub(r"[^a-zA-Z0-9]+", "_", slug).upper()
    desc = description or f"a rule-based automation agent ({slug})"
    return {
        TOKEN_NAME: name,
        TOKEN_SLUG: slug,
        TOKEN_MODULE: module,
        TOKEN_DESC: desc,
    }


def scaffold(name: str, dest: Path, description: str | None) -> Path:
    ctx = build_context(name, description)
    root = dest / ctx[TOKEN_SLUG]
    if root.exists():
        raise FileExistsError(f"Target already exists: {root}")
    for rel_path, template in FILES.items():
        target = root / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render(template, ctx), encoding="utf-8")
    return root


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Scaffold a new AGENTS.md-driven automation agent."
    )
    parser.add_argument("name", help="Agent name, e.g. 'slack-digest-agent'.")
    parser.add_argument(
        "--dir",
        default=".",
        help="Destination directory the new agent folder is created in.",
    )
    parser.add_argument(
        "--description",
        help="One-line description of what the agent does.",
    )
    args = parser.parse_args(argv)

    try:
        root = scaffold(args.name, Path(args.dir), args.description)
    except (FileExistsError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Created {root}")
    print("Next steps:")
    print(f"  cd {root}")
    print(
        "  python -m venv .venv && source .venv/bin/activate  # (Windows: .venv\\Scripts\\activate)"
    )
    print("  pip install -r requirements.txt")
    print("  python -m src.cli validate")
    print("  pytest")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
