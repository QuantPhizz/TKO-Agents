"""OAuth 2.0 handling for the Gmail API (installed-app / desktop flow).

Responsibilities:
  - Load an existing token from disk and refresh it if expired.
  - Run the interactive consent flow when no valid token exists.
  - Persist the refreshed token so subsequent runs are non-interactive.

Scope defaults to gmail.modify (read + modify state + move to Trash), which is
enough for every action except permanent deletion. See AGENTS.md section 4.
"""

from __future__ import annotations

import os

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

DEFAULT_SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]


def get_credentials(
    client_secret_path: str,
    token_path: str,
    scopes: list[str] | None = None,
    *,
    allow_interactive: bool = True,
) -> Credentials:
    """Return valid Gmail credentials, refreshing or consenting as needed.

    Args:
        client_secret_path: Path to the OAuth client secret JSON from Google Cloud.
        token_path: Where the user token is read from and written to.
        scopes: OAuth scopes; defaults to gmail.modify.
        allow_interactive: If False, never open a browser; raise instead. Use for
            scheduled/unattended runs so they fail loudly rather than hanging.

    Raises:
        FileNotFoundError: If the client secret is missing when consent is needed.
        RuntimeError: If interactive consent is required but disabled.
    """
    scopes = scopes or DEFAULT_SCOPES
    creds: Credentials | None = None

    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, scopes)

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
    fd = os.open(token_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(creds.to_json())
    try:
        os.chmod(token_path, 0o600)
    except OSError:
        pass
