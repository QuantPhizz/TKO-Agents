# AGENTS.md — Gmail Filter Agent

> Purpose of this file: instruct an AI coding agent how to build, extend, and
> maintain **scripts for automated email filtering for Gmail**. Read this file
> fully before writing any code. Follow it exactly. When a decision is not
> covered here, prefer the simplest, safest, most reversible option and note it.
>
> **Portability:** `AGENTS.md` is the cross-tool standard that most coding
> agents auto-detect. If your tool expects a different filename, copy or rename
> this file: `CLAUDE.md` (Claude Code), `AGENTS.md`/`.cursorrules` (Cursor),
> `.github/copilot-instructions.md` (Copilot). The contents stay identical.

---

## 1. MISSION

Build a small, dependable toolkit that automatically triages a Gmail inbox:
read incoming mail, classify it against a set of user-defined rules, and take
actions (label, archive, mark read, star, trash, forward) — safely, idempotently,
and on a schedule.

Success = the owner can point the tool at their Gmail account, define rules in a
single config file, run it (or let it run on a cron), and trust that it will not
lose or misfile mail.

Non-goals (do NOT build these unless explicitly asked):
- A full email client or web UI.
- ML/LLM-based classification (keep v1 deterministic and rule-based).
- Sending marketing/bulk mail.
- Anything that permanently deletes mail without a dry-run + explicit opt-in.

---

## 2. TECH STACK (locked for v1)

- **Language:** Python 3.11+
- **API:** Gmail API v1 via `google-api-python-client`
- **Auth:** OAuth 2.0 Desktop-app flow via `google-auth-oauthlib`
  (installed-app flow, offline access, refresh token persisted locally)
- **Config:** YAML (`rules.yaml`) for rules; `.env` for paths/toggles
- **CLI:** `argparse` (stdlib) — no heavy framework
- **Testing:** `pytest` with the Gmail service mocked (never hit the live API in tests)
- **Lint/format:** `ruff` + `black`

Pinned dependencies (`requirements.txt`):
```
google-api-python-client>=2.120
google-auth-oauthlib>=1.2
google-auth>=2.29
PyYAML>=6.0
python-dotenv>=1.0
pytest>=8.0
```

**Fallback (only if the owner explicitly cannot use the Gmail API / OAuth):**
Google Apps Script (`.gs`) using `GmailApp`, deployed as a time-driven trigger.
Document it in `docs/apps-script-fallback.md`; do not build both by default.

---

## 3. PROJECT STRUCTURE (create exactly this)

```
gmail-filter-agent/
├── AGENTS.md               # this file
├── README.md               # setup + usage, generated as part of the build
├── requirements.txt
├── .env.example            # documents every env var; never contains secrets
├── .gitignore              # MUST ignore secrets (see §5)
├── rules.example.yaml      # sample rules the user copies to rules.yaml
├── src/
│   ├── __init__.py
│   ├── auth.py             # OAuth flow, token load/refresh/persist
│   ├── gmail_client.py     # thin wrapper over Gmail API (list/get/modify/etc.)
│   ├── rules.py            # load + validate rules.yaml into typed objects
│   ├── matcher.py          # pure functions: does message X match rule Y?
│   ├── actions.py          # apply actions to a message (label/archive/etc.)
│   ├── engine.py           # orchestration: fetch → match → act → report
│   └── cli.py              # argparse entrypoint
├── tests/
│   ├── test_matcher.py
│   ├── test_rules.py
│   └── test_engine.py
└── docs/
    └── setup.md            # OAuth/Cloud Console setup walkthrough
```

Entrypoint: `python -m src.cli` (also expose `run`, `auth`, `list-labels`, `validate`).

---

## 4. GMAIL API SCOPES (least privilege)

- Default scope: `https://www.googleapis.com/auth/gmail.modify`
  (read + modify labels/state + move to trash; canNOT permanently delete).
- Do **NOT** request `https://mail.google.com/` (full access) unless the owner
  explicitly needs permanent deletion. Permanent delete is off by default.
- Read-only "preview" mode may use `gmail.readonly`, but the default flow uses
  `gmail.modify` so `--apply` works without re-consent.

If scopes change, delete the stored token so the user re-consents. Never
silently downgrade or expand scopes.

---

## 5. SECRETS & SAFETY (NON-NEGOTIABLE)

1. **Never commit credentials.** `.gitignore` MUST include:
   ```
   client_secret*.json
   token.json
   .env
   *.pickle
   __pycache__/
   .venv/
   ```
2. `client_secret.json` (OAuth client) and `token.json` (user token) live only
   on the local machine. Paths are configurable via `.env`
   (`GMAIL_CLIENT_SECRET`, `GMAIL_TOKEN_PATH`).
3. `.env.example` documents every variable with placeholder values — never real ones.
4. If you ever detect a real secret heading into a tracked file, STOP and flag it.
5. **Dry-run is the default.** The engine must run in preview mode unless the
   user passes `--apply`. Preview prints exactly what *would* happen and changes nothing.
6. **Never permanently delete by default.** "Delete" = move to Trash (recoverable).
   Permanent deletion requires both a `permanent_delete: true` rule flag AND the
   `--allow-permanent-delete` CLI flag.
7. **Idempotency:** re-running the tool on the same inbox state must not duplicate
   actions or thrash labels. Check current message state before acting.
8. **Rate limits:** batch reads, back off on HTTP 429/5xx with exponential retry,
   and cap actions per run via `MAX_ACTIONS_PER_RUN` (default 500).

---

## 6. RULES FORMAT (design `rules.yaml` around this)

Rules are evaluated top-to-bottom. Each rule has `match` conditions (AND by
default; support `any_of` for OR) and an ordered list of `actions`.

```yaml
# rules.example.yaml
settings:
  stop_on_first_match: false   # if true, first matching rule wins for a message
  default_query: "newer_than:7d"  # Gmail search narrowing which messages are scanned

rules:
  - name: "Newsletters → Read Later"
    match:
      from_contains: ["newsletter@", "substack.com", "mailchimp"]
      subject_matches: ".*(digest|weekly|newsletter).*"   # regex, case-insensitive
    actions:
      - add_label: "Read Later"
      - mark_read: true
      - archive: true

  - name: "Receipts → Finance"
    match:
      any_of:
        subject_contains: ["receipt", "invoice", "order confirmation"]
        from_contains: ["billing@", "no-reply@stripe.com"]
    actions:
      - add_label: "Finance/Receipts"

  - name: "Obvious spam → Trash"
    match:
      from_contains: ["@spammydomain.example"]
    actions:
      - trash: true   # goes to Trash, NOT permanent delete
```

Supported match keys (implement all): `from_contains`, `from_matches` (regex),
`to_contains`, `subject_contains`, `subject_matches` (regex),
`body_contains`, `has_attachment` (bool), `is_unread` (bool),
`older_than` / `newer_than` (Gmail duration strings), `label_is`, `any_of`.

Supported actions (implement all): `add_label`, `remove_label`, `mark_read`,
`mark_unread`, `star`, `unstar`, `archive` (remove INBOX), `trash`,
`forward_to` (email address), `permanent_delete` (gated per §5).

Auto-create labels that don't exist (nested via `/`). Log every created label.

---

## 7. VALIDATION RULES (fail fast, fail loud)

- On startup, load and **validate** `rules.yaml` before touching Gmail. Reject
  unknown match/action keys, bad regexes, and empty rules with a clear message.
- `validate` CLI command checks config and exits 0/1 without calling Gmail.
- Every regex is compiled with `re.IGNORECASE`; a bad pattern is a hard error
  naming the rule.
- A rule with zero match conditions is an error (would match everything).

---

## 8. ENGINE BEHAVIOUR

1. Authenticate (refresh token if expired; run consent flow if no token).
2. Build the Gmail query from `settings.default_query` and fetch message IDs
   (paginate; respect `MAX_ACTIONS_PER_RUN`).
3. For each message: fetch metadata/headers (and body only if a rule needs it).
4. Evaluate rules in order; collect actions (respect `stop_on_first_match`).
5. **Dry-run:** print a per-message plan table. **Apply:** execute via batch
   modify where possible.
6. Print a summary report: scanned, matched, actions applied (by type), errors,
   labels created, elapsed time.
7. Exit non-zero if any action failed.

Keep `matcher.py` **pure** (no I/O) so it is trivially unit-testable.

---

## 9. CODING STANDARDS

- Type hints on all public functions; dataclasses for `Rule`, `Match`, `Action`.
- No network calls in `matcher.py` or `rules.py`.
- All Gmail calls go through `gmail_client.py` (single choke point for retries,
  logging, and mocking in tests).
- Structured logging via `logging` (INFO default, `--verbose` → DEBUG). Never
  log full message bodies or tokens.
- Docstrings explain intent, not mechanics. No narration comments.
- Handle `HttpError`: retry 429/500/503 with exponential backoff (max 5),
  surface 401 as "re-auth needed", never swallow errors silently.

---

## 10. TESTING (required before claiming done)

- Mock the Gmail service object; tests must never hit the network.
- `test_matcher.py`: cover every match key, `any_of`, regex case-insensitivity,
  and non-matches.
- `test_rules.py`: valid config loads; invalid keys/regex/empty-match rejected.
- `test_engine.py`: dry-run performs zero mutations; `--apply` calls the client
  with expected args; `stop_on_first_match` honoured; idempotency (second run =
  no-ops).
- Run `ruff check`, `black --check`, and `pytest` — all green — before reporting
  completion. State the actual command output as evidence; do not assert success
  without running them.

---

## 11. SCHEDULING / DEPLOYMENT

**Target OS for this deployment: Windows.** Use PowerShell paths/commands and
Windows Task Scheduler. (Unix cron/launchd examples retained at the bottom only
for portability if the target ever changes.)

### 11a. Windows setup (PowerShell)
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# First run is interactive (opens a browser for Google consent):
python -m src.cli auth
python -m src.cli run            # dry-run, mutates nothing
python -m src.cli run --apply    # applies actions
```
If activation is blocked: `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`.
Prefer the `py` launcher over bare `python` on Windows.

### 11b. Windows Task Scheduler (recommended for automation)
Do NOT auto-create the task without asking. Document this in `README.md`.
Create a scheduled task that runs every 15 minutes using the venv's python
directly (no activation needed) so consent-free runs use the stored refresh token:
```powershell
$py   = "C:\path\to\gmail-filter-agent\.venv\Scripts\python.exe"
$proj = "C:\path\to\gmail-filter-agent"
$action  = New-ScheduledTaskAction -Execute $py -Argument "-m src.cli run --apply" -WorkingDirectory $proj
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName "GmailFilterAgent" -Action $action -Trigger $trigger -Description "Automated Gmail filtering"
```
Notes:
- Redirect output to a log by wrapping in a `.ps1` that appends to `run.log`,
  since Task Scheduler args don't support shell redirection directly.
- Set the task to "Run whether user is logged on or not" only after the first
  interactive `auth` run has produced `token.json`.
- Use `-WorkingDirectory` so relative paths (`rules.yaml`, `token.json`) resolve.

### 11c. Unix fallback (only if target changes)
- **macOS/Linux cron:** `*/15 * * * * cd /path && .venv/bin/python -m src.cli run --apply >> run.log 2>&1`
- **launchd** plist for macOS as an alternative.

The first run must always be interactive (browser consent); subsequent runs use
the persisted refresh token.

---

## 12. BUILD ORDER (follow this sequence)

1. Scaffold structure (§3), `requirements.txt`, `.gitignore`, `.env.example`.
2. `rules.py` + `rules.example.yaml` + `test_rules.py` (validate first, TDD).
3. `matcher.py` + `test_matcher.py` (pure logic, TDD).
4. `auth.py` + `gmail_client.py` (OAuth + API wrapper with retries).
5. `actions.py`, then `engine.py` (dry-run first, then `--apply`).
6. `cli.py` wiring (`auth`, `validate`, `list-labels`, `run`).
7. `test_engine.py`, then `docs/setup.md` + `README.md`.
8. Run lint + tests, report evidence, then stop and ask before registering the
   Windows scheduled task or any live `--apply` against a real inbox.

---

## 13. DEFINITION OF DONE

- [ ] `python -m src.cli validate` passes on `rules.example.yaml`.
- [ ] `python -m src.cli run` (dry-run) prints a plan and mutates nothing.
- [ ] `--apply` executes actions and is idempotent on re-run.
- [ ] No secrets tracked by git; `.gitignore` verified.
- [ ] `ruff`, `black --check`, `pytest` all green (with shown output).
- [ ] `README.md` + `docs/setup.md` let a new user go from zero to first run.
