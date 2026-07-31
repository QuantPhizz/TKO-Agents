# Gmail Filter Agent

Automated, rule-based Gmail triage. Define rules in one YAML file, then run the
tool (or schedule it) to label, archive, mark read, star, forward, or trash mail
automatically. Safe by default: it previews changes unless you pass `--apply`,
and it never permanently deletes without an explicit opt-in.

## Features

- Deterministic, top-to-bottom rule evaluation (AND conditions + `any_of` OR).
- Actions: add/remove label, mark read/unread, star/unstar, archive, trash,
  (preview) forward, and gated permanent delete.
- **Dry-run by default** — nothing changes until you add `--apply`.
- **Idempotent** — re-running does not re-apply changes already in place.
- Auto-creates missing labels (including nested `Parent/Child`).
- Least-privilege OAuth scope (`gmail.modify`) — cannot permanently delete by default.
- Retries with backoff on Gmail rate limits; hard cap on actions per run.

## Requirements

- Python 3.11+ (already installed on the target machine)
- A Google account with the Gmail API enabled and an OAuth **Desktop** client
  (see [`docs/setup.md`](docs/setup.md))

## Quick start (Windows / PowerShell)

Run these **inside the project folder** (e.g. `C:\Users\johnr\gmail-filter-agent`),
not in `System32`:

```powershell
cd C:\Users\johnr\gmail-filter-agent

# 1. Create and use a virtual environment
py -m venv .venv
.venv\Scripts\Activate.ps1
# If activation is blocked:
#   Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure
copy .env.example .env
copy rules.example.yaml rules.yaml
#   Put your downloaded OAuth file in this folder as client_secret.json
#   (see docs/setup.md)

# 4. Check your rules (no Gmail calls)
python -m src.cli validate

# 5. One-time Google sign-in (opens a browser)
python -m src.cli auth

# 6. Preview what would happen — changes nothing
python -m src.cli run

# 7. Apply for real
python -m src.cli run --apply
```

> You do **not** need to activate the venv to run the tool later. You can always
> call the venv's Python directly, which is what the scheduled task uses:
> `C:\Users\johnr\gmail-filter-agent\.venv\Scripts\python.exe -m src.cli run --apply`

## Commands

| Command | What it does |
|---|---|
| `python -m src.cli validate` | Load and validate `rules.yaml`. No Gmail calls. |
| `python -m src.cli auth` | One-time interactive Google consent; saves `token.json`. |
| `python -m src.cli list-labels` | Print all labels in the account. |
| `python -m src.cli run` | Dry-run: show what would happen. Changes nothing. |
| `python -m src.cli run --apply` | Apply actions to the inbox. |

Useful flags: `--rules <path>`, `--query "<gmail search>"`, `-v` (verbose),
`--allow-permanent-delete` (dangerous, off by default).

## Writing rules

Copy `rules.example.yaml` to `rules.yaml` and edit. Rules run top-to-bottom.
Within `match`, all keys must pass (AND); nest keys under `any_of` for OR.

```yaml
settings:
  stop_on_first_match: false
  default_query: "newer_than:7d"

rules:
  - name: "Newsletters -> Read Later"
    match:
      from_contains: ["newsletter@", "substack.com"]
      subject_matches: ".*(digest|weekly|newsletter).*"   # regex, case-insensitive
    actions:
      - add_label: "Read Later"
      - mark_read: true
      - archive: true
```

**Match keys:** `from_contains`, `from_matches` (regex), `to_contains`,
`subject_contains`, `subject_matches` (regex), `body_contains`, `has_attachment`,
`is_unread`, `label_is`, `older_than`, `newer_than`, `any_of`.

**Actions:** `add_label`, `remove_label`, `mark_read`, `mark_unread`, `star`,
`unstar`, `archive`, `trash`, `forward_to`, `permanent_delete`.

> **Note on `forward_to`:** forwarding requires an additional `gmail.send` scope
> and is **preview-only in this version** — the run report shows what it would
> forward but does not send. Tell us if the client needs live forwarding and it
> can be enabled.

## Scheduling on Windows (Task Scheduler)

Run every 15 minutes, unattended, using the venv's Python directly (no
activation needed). Do the interactive `auth` step once first so `token.json`
exists.

```powershell
$py   = "C:\Users\johnr\gmail-filter-agent\.venv\Scripts\python.exe"
$proj = "C:\Users\johnr\gmail-filter-agent"
$action  = New-ScheduledTaskAction -Execute $py -Argument "-m src.cli run --apply" -WorkingDirectory $proj
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName "GmailFilterAgent" -Action $action -Trigger $trigger -Description "Automated Gmail filtering"
```

To remove it: `Unregister-ScheduledTask -TaskName "GmailFilterAgent" -Confirm:$false`

## Safety

- Dry-run is the default. `--apply` is required to change anything.
- "Trash" moves mail to Gmail Trash (recoverable for 30 days). It is **not**
  permanent deletion.
- Permanent deletion requires BOTH a `permanent_delete: true` rule AND the
  `--allow-permanent-delete` flag.
- `MAX_ACTIONS_PER_RUN` (default 500, set in `.env`) caps how many messages a
  single run touches.
- Secrets (`client_secret.json`, `token.json`, `.env`) are git-ignored. Never
  commit them.

## Development

```bash
pip install -r requirements.txt ruff black
ruff check src tests
black --check src tests
pytest
```

Tests mock Gmail entirely — they never hit the network.
