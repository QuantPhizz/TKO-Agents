from __future__ import annotations

import json
import os
import stat
from types import SimpleNamespace

import src.auth as auth_mod


def test_atomic_file_fallback_writes_0600(tmp_path, monkeypatch):
    monkeypatch.setenv("GMAIL_TOKEN_STORAGE", "file")
    token_file = tmp_path / "creds" / "token.json"
    fake_creds = SimpleNamespace(to_json=lambda: json.dumps({"token": "tok", "refresh_token": "ref"}))

    auth_mod._save_token(fake_creds, str(token_file))

    assert token_file.exists()
    assert stat.S_IMODE(os.stat(token_file).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(token_file.parent).st_mode) == 0o700
    assert json.loads(token_file.read_text(encoding="utf-8"))["refresh_token"] == "ref"


def test_keychain_storage_avoids_plaintext_file(tmp_path, monkeypatch):
    monkeypatch.setenv("GMAIL_TOKEN_STORAGE", "keychain")
    stored: dict[str, str] = {}
    monkeypatch.setattr(auth_mod, "_write_keychain", lambda acct, val: stored.__setitem__(acct, val) is None or True)
    monkeypatch.setattr(auth_mod, "_read_keychain", lambda acct: stored.get(acct))

    token_file = tmp_path / "token.json"
    fake_creds = SimpleNamespace(to_json=lambda: json.dumps({"token": "kc-tok", "refresh_token": "kc-ref"}))
    auth_mod._save_token(fake_creds, str(token_file))

    assert not token_file.exists()
    assert len(stored) == 1
