# Receiving webhook deliveries from a GitHub App

`ow serve` receives GitHub's deliveries, checks each one and stores the answer in a job ledger
([ADR 0031](../decisions/0031-webhook-intake.md), [ADR 0032](../decisions/0032-webhook-listener.md)). Nothing runs
because of a delivery yet: intake records which failed workflow run of which commit was reported, and that is all.
This guide sets it up once, for one repository you own.

## 1. Create a private GitHub App

On GitHub, go to Settings › Developer settings › GitHub Apps › New GitHub App.

- **Name and homepage:** anything; the homepage can be the repository's URL.
- **Webhook:** active. The URL is the public address of your forwarder (step 4), ending in `/webhook`.
- **Webhook secret:** a long random value. Make one and keep it in a file only you can read:

  ```bash
  mkdir -p ~/.config/orderwitness-intake
  python3 -c "import secrets; print(secrets.token_hex(32))" > ~/.config/orderwitness-intake/webhook-secret
  chmod 600 ~/.config/orderwitness-intake/webhook-secret
  ```

  Paste the same value into the App's settings. `ow serve` refuses a secret file that anyone else may read.
- **Permissions:** Actions, read-only, so that a later step can fetch the failed run's incident. Nothing else.
  OrderWitness never needs write access to code, pull requests or branches.
- **Events:** Workflow run only.
- **Where can this App be installed:** only on this account. A public App could be installed by anyone, and every
  delivery from their installations would be stored as refused.

Create it, then install it (Install App) on **one** repository: the one whose CI runs the recorder.

## 2. Write the allowlist

The allowlist names each installation and the one repository it may report on, by numeric ID. Find both with the
GitHub CLI (the installation ID is also the number at the end of the installation's settings URL):

```bash
gh api repos/OWNER/REPO --jq .id
```

Then write `~/.config/orderwitness-intake/allowlist.json`:

```json
{
  "installations": [
    {"id": 12345678, "repository_id": 987654321, "repository": "OWNER/REPO"}
  ]
}
```

## 3. Start the listener

```bash
uv run ow serve --ledger ~/orderwitness/intake.db \
  --secret-file ~/.config/orderwitness-intake/webhook-secret \
  --allowlist ~/.config/orderwitness-intake/allowlist.json
```

It listens on `http://127.0.0.1:8787/webhook` and prints one line per delivery. It binds a loopback address only.

## 4. Forward to it

GitHub has to reach the listener. Run a tunnel or a reverse proxy that terminates TLS on a public HTTPS address and
forwards `POST /webhook` to `http://127.0.0.1:8787/webhook`, and put that public address in the App's webhook URL.
The forwarder decides nothing: every delivery is judged by its signature, so a request that did not come from GitHub
is refused whichever way it arrived.

GitHub sends a `ping` when the webhook is saved; the listener answers it with 200 and prints
`a delivery: ignored, ping (200): ping; nothing stored`.

## 5. Check a delivery

Make the repository's CI fail once. The listener prints a line like:

```text
delivery 0b7c…: recorded (202): run 123456 failed
```

The App's Advanced tab shows each delivery and the status the listener gave it. Redelivering one from there gets the
same answer, marked `as first answered`, and stores nothing new. `ow status --ledger ~/orderwitness/intake.db
--deliveries` lists every stored delivery with its answer, without changing the ledger.

## What each answer means

| Answer | Status | When |
|:--|:--|:--|
| recorded | 202 | A completed, failed `workflow_run` of the approved repository, with its head in that repository |
| ignored | 200 | A `ping`, a run that did not fail, or a run attempt another delivery already recorded |
| refused | 400, 401, 403, 409, 413 | A bad signature (401, not stored), an installation or repository not on the allowlist, a fork's run (403), another event or a malformed body (400), a known delivery ID with another body (409), or a body over 1 MiB (413, not read) |

## Stopping

Ctrl-C stops the listener. Deliveries GitHub sends while it is stopped fail on GitHub's side, and GitHub does not
send them again by itself; redeliver them from the App's Advanced tab once it runs again.
