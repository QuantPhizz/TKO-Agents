# Setup: Gmail API credentials (one-time)

The agent talks to Gmail through the official Gmail API using OAuth. You need to
create an OAuth **Desktop** client once and download its JSON file. This takes
about 5 minutes.

## 1. Create / choose a Google Cloud project

1. Go to <https://console.cloud.google.com/>.
2. Top bar → project dropdown → **New Project** (or pick an existing one).
3. Give it a name like `gmail-filter-agent` and create it.

## 2. Enable the Gmail API

1. In the console, open **APIs & Services → Library**.
2. Search for **Gmail API** and click **Enable**.

## 3. Configure the OAuth consent screen

1. **APIs & Services → OAuth consent screen**.
2. User type: **External** (unless it's a Google Workspace org account, then
   Internal is fine). Click **Create**.
3. Fill in the required fields (app name, your support email, developer email).
   You can leave optional fields blank.
4. **Scopes:** you don't need to add scopes here manually; the app requests
   `gmail.modify` at sign-in.
5. **Test users:** add the Gmail address you want to filter. While the app is in
   "Testing" mode, only listed test users can authorise it — that's fine for a
   single-account tool.
6. Save.

## 4. Create the OAuth client (Desktop)

1. **APIs & Services → Credentials → Create Credentials → OAuth client ID**.
2. Application type: **Desktop app**.
3. Name it (e.g. `gmail-filter-desktop`) and click **Create**.
4. Click **Download JSON**.

## 5. Put the file in the project

1. Rename the downloaded file to **`client_secret.json`**.
2. Move it into the project folder next to `README.md`
   (e.g. `C:\Users\johnr\gmail-filter-agent\client_secret.json`).
3. This file is git-ignored — never commit it or share it.

If you prefer a different filename or location, set `GMAIL_CLIENT_SECRET` in your
`.env` to point at it.

## 6. First sign-in

From the project folder, with the venv active:

```powershell
python -m src.cli auth
```

A browser window opens. Sign in with the Gmail account you added as a test user
and approve access. On success, a `token.json` file is written to the project
folder. Subsequent runs reuse it and won't prompt again.

## Troubleshooting

- **"Access blocked / app not verified"** — make sure your Gmail address is added
  under **Test users** on the OAuth consent screen. Testing mode is expected for
  a personal tool; you can proceed past the "unverified" warning for your own
  test-user account.
- **`FileNotFoundError: OAuth client secret not found`** — `client_secret.json`
  isn't in the folder, or `GMAIL_CLIENT_SECRET` points to the wrong path.
- **401 Unauthorized during a run** — the token expired or was revoked. Delete
  `token.json` and run `python -m src.cli auth` again.
- **Token stops working after changing scopes** — delete `token.json` and
  re-authorise so Google re-issues the token with the new scope.

## Security notes

- `client_secret.json` and `token.json` stay on this machine only.
- The default scope is `gmail.modify`: read, label, change state, and move to
  Trash. It **cannot** permanently delete mail. Permanent deletion is a separate,
  explicitly opted-in path (`--allow-permanent-delete`).
