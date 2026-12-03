"""OAuth 2.0 handling for the Gmail API (installed-app / desktop flow).

Responsibilities:
  - Load an existing token from OS Keychain (macOS Keychain via `/usr/bin/security` or
    `keyring`), migrating from legacy `token.json` when needed, and refresh if expired.
  - Persist refreshed tokens back into OS Keychain (or atomic `0600` temp-rename if
    explicitly configured for file fallback).
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

DEFAULT_SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]
KEYCHAIN_SERVICE = "com.tko.gmail-filter-agent"


def _keychain_account(token_path: str) -> str:
    resolved = str(Path(token_path).expanduser().resolve())
    digest = hashlib.sha256(resolved.encode("utf-8")).hexdigest()[:16]
    return f"oauth-token:{digest}"


def _read_keychain(account: str) -> str | None:
    try:
        import keyring  # type: ignore[import-not-found]

        val = keyring.get_password(KEYCHAIN_SERVICE, account)
        if val:
            return val
    except Exception:
        pass
    if sys.platform != "darwin":
        return None
    proc = subprocess.run(
        ["/usr/bin/security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", account, "-w"],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout.strip()
    return None


def _write_keychain(account: str, payload: str) -> bool:
    try:
        import keyring  # type: ignore[import-not-found]

        keyring.set_password(KEYCHAIN_SERVICE, account, payload)
        return True
    except Exception:
        pass
    if sys.platform != "darwin":
        return False
    proc = subprocess.run(
        ["/usr/bin/security", "add-generic-password", "-U", "-s", KEYCHAIN_SERVICE, "-a", account, "-w", payload],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    return proc.returncode == 0


def _use_keychain() -> bool:
    mode = os.environ.get("GMAIL_TOKEN_STORAGE", "").strip().lower()
    if mode == "file":
        return False
    if mode == "keychain":
        return True
    return sys.platform == "darwin"


def get_credentials(
    client_secret_path: str,
    token_path: str,
    scopes: list[str] | None = None,
    *,
    allow_interactive: bool = True,
) -> Credentials:
    """Return valid Gmail credentials, preferring OS Keychain over plaintext token.json."""
    scopes = scopes or DEFAULT_SCOPES
    creds: Credentials | None = None
    account = _keychain_account(token_path)

    if _use_keychain():
        raw_kc = _read_keychain(account)
        if raw_kc:
            creds = Credentials.from_authorized_user_info(json.loads(raw_kc), scopes)

    if creds is None and os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, scopes)
        if creds and creds.valid and _use_keychain():
            _save_token(creds, token_path)

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        _save_token(creds, token_path)
        return creds

    if not allow_interactive:
        raise RuntimeError(
            "No valid Gmail token and interactive consent is disabled. "
            "Run `python -m src.cli auth` once to authorise."
        )

    if not os.path.exists(client_secret_path):
        raise FileNotFoundError(
            f"OAuth client secret not found at '{client_secret_path}'. "
            "Download it from Google Cloud Console (see docs/setup.md)."
        )

    flow = InstalledAppFlow.from_client_secrets_file(client_secret_path, scopes)
    creds = flow.run_local_server(port=0)
    _save_token(creds, token_path)
    return creds


def _save_token(creds: Credentials, token_path: str) -> None:
    payload = creds.to_json()
    if _use_keychain() and _write_keychain(_keychain_account(token_path), payload):
        return

    dest = Path(token_path)
    dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(dest.parent, 0o700)
    except OSError:
        pass
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(dest.parent),
            prefix=f".{dest.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = handle.name
            os.chmod(tmp_path, 0o600)
            handle.write(payload)
        os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, str(dest))
        os.chmod(str(dest), 0o600)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
