# agent-factory

A scaffolder for **AGENTS.md-driven, rule-based automation agents** — the same
architecture used by [`gmail-filter-agent`](../gmail-filter-agent).

`create_agent.py` stamps out a new, self-contained agent project with:

- an **`AGENTS.md`** build spec (the contract an AI coding agent follows),
- a runnable Python skeleton built around the **`rules → match → act`** pipeline,
- a **strict YAML rules validator**,
- **dry-run-by-default** engine semantics (nothing changes without `--apply`),
- **pytest** tests and **ruff/black** config,

so the generated project passes `python -m src.cli validate` and `pytest`
immediately — a green starting point before any domain logic is written.

## Usage

```bash
python create_agent.py <agent-name> [--dir DEST] [--description "..."]
```

Examples:

```bash
# Create ./slack-digest-agent/
python create_agent.py slack-digest-agent --description "Summarise Slack channels"

# Create it somewhere else
python create_agent.py rss-triage-agent --dir ~/projects
```

The name is slugified for the folder (e.g. `Slack Digest` → `slack-digest`).

## What you get

```
<agent-slug>/
├── AGENTS.md            # build spec — read this first
├── README.md
├── requirements.txt
├── pyproject.toml       # ruff + black + pytest config
├── .env.example
├── .gitignore           # ignores .env, tokens, secrets, venv, local rules
├── rules.example.yaml
├── src/
│   ├── rules.py         # load + validate rules.yaml (strict)
│   ├── matcher.py       # PURE match logic (no I/O)
│   ├── engine.py        # fetch → match → act, dry-run by default
│   └── cli.py           # validate / run
└── tests/               # passing tests out of the box
```

## After scaffolding

```bash
cd <agent-slug>
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m src.cli validate     # OK
pytest                         # green
```

Then implement the parts marked `TODO`:
- `src/rules.py` — add the match keys / actions your domain needs.
- `src/matcher.py` — evaluate those match keys.
- `src/engine.py` — `fetch_items()` and `apply_action()` for your source system.

Follow the generated `AGENTS.md` for the full build order and Definition of Done.
