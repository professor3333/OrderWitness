# Receiving webhook deliveries from a GitHub App

`ow serve` receives GitHub's deliveries, checks each one and stores the answer in a job ledger
([ADR 0031](../decisions/0031-webhook-intake.md), [ADR 0032](../decisions/0032-webhook-listener.md)). Then:

- `ow fetch` downloads the stream each recorded run kept and captures its incident
  ([ADR 0034](../decisions/0034-fetching-a-recorded-stream.md));
- `ow snapshot` downloads the source of that commit ([ADR 0036](../decisions/0036-commit-snapshots.md));
- `ow publish-check` posts a finding you accepted and approved to its commit as an advisory, neutral check
  ([ADR 0035](../decisions/0035-advisory-check.md)).

The listener itself runs nothing: a delivery's job starts when you run `ow investigate --delivery`
([ADR 0037](../decisions/0037-jobs-from-deliveries.md)), or when a worker you started with `ow work` takes it up
([ADR 0040](../decisions/0040-delivery-worker.md)). Without a listener, `ow pull` takes the same deliveries from the
App's own delivery log, so nothing on the machine listens on the network
([ADR 0042](../decisions/0042-pulling-deliveries.md)). This guide sets it up once, for one repository you own.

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
- **Permissions:** Actions, read-only, so that `ow fetch` can download the failed run's stream; Contents, read-only,
  so that `ow snapshot` can download the commit's source; and Checks, read and write, so that `ow publish-check` can
  post an advisory check. Nothing else. Each token OrderWitness asks for is limited to one repository and the one
  permission its call needs. OrderWitness never needs write access to code, pull requests or branches.
- **Events:** Workflow run only.
- **Where can this App be installed:** only on this account. A public App could be installed by anyone, and every
  delivery from their installations would be stored as refused.

Create it, then install it (Install App) on **one** repository: the one whose CI runs the recorder
([recording a project's CI run](recording-ci.md) shows the job).

For `ow fetch`, note the **Client ID** on the App's General page, and under "Private keys" choose "Generate a private
key". Keep the downloaded file beside the secret, readable by you only:

```bash
mv ~/Downloads/YOUR-APP.*.private-key.pem ~/.config/orderwitness-intake/app.pem
chmod 600 ~/.config/orderwitness-intake/app.pem
```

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

### Or pull, with nothing listening

Steps 3 and 4 are optional. GitHub logs every delivery it sends the App for three days, whether or not it arrived, and
the App can read that log with its own key. Leave the webhook URL pointing at an address that never answers, such as
`https://example.invalid/webhook`, and take the deliveries from the log instead:

```bash
uv run ow pull --ledger ~/orderwitness/intake.db \
  --allowlist ~/.config/orderwitness-intake/allowlist.json \
  --secret-file ~/.config/orderwitness-intake/webhook-secret \
  --app-client-id Iv23li… --app-key ~/.config/orderwitness-intake/app.pem
```

It prints one line per delivery the ledger had not stored, as the listener would have answered it, then a count of
what it skipped: deliveries stored before, by either way, and pings. Each logged payload is serialized compactly and
used only if those bytes carry the logged `X-Hub-Signature-256` under your webhook secret; a delivery that does not is
refused and not stored. GitHub shows every attempt in the App's Advanced tab as failed, which is expected. A delivery
not pulled within three days is gone from the log, so pull at least daily, or let the worker do it (see
[Steps 6 to 8 as deliveries arrive](#steps-6-to-8-as-deliveries-arrive)).

## 5. Check a delivery

Make the repository's CI fail once. The listener prints a line like:

```text
delivery 0b7c…: recorded (202): run 123456 failed
```

The App's Advanced tab shows each delivery and the status the listener gave it. Redelivering one from there gets the
same answer, marked `as first answered`, and stores nothing new. `ow status --ledger ~/orderwitness/intake.db
--deliveries` lists every stored delivery with its answer, without changing the ledger.

## 6. Fetch a recorded run's stream

```bash
uv run ow fetch --ledger ~/orderwitness/intake.db \
  --allowlist ~/.config/orderwitness-intake/allowlist.json \
  --app-client-id YOUR_CLIENT_ID --app-key ~/.config/orderwitness-intake/app.pem
```

For each recorded delivery not fetched yet, it asks GitHub for a token limited to that repository and Actions read,
downloads the run's `orderwitness-events` artifact and captures it as `ow capture` does. It prints one line per
delivery; a captured incident is written beside the ledger, in `intake.db.incidents/`, under its digest:

```text
delivery 0b7c…: captured: tests/test_config.py::test_default failed in call with builtins.AssertionError at tests/test_config.py:7, after 41 tests
  incident /Users/you/orderwitness/intake.db.incidents/5e1f….json
```

Each delivery is fetched once; `--delivery ID` shows the outcome again. If GitHub cannot be reached, the command
stops with exit status 3 and records nothing for that delivery, so running it again tries again. A captured incident
still needs its commit's source (step 7) and an approved image before `ow confirm` can replay it.

| Fetch | When |
|:--|:--|
| captured | The stream gave an incident |
| an `ow capture` reason | The stream was downloaded but gave no incident, such as `missing_worker_order` for a parallel run |
| no_artifact, ambiguous | The run kept no unexpired `orderwitness-events` artifact, or more than one |
| wrong_run | The artifact names another run, repository or commit than the delivery |
| too_large, bad_archive | The artifact or its file is over 32 MiB, or the archive does not hold exactly `ow-events.jsonl` |
| refused | GitHub refused the token or a request, with its status: check the App's permission and installation |

## 7. Snapshot the commit's source

```bash
uv run ow snapshot --ledger ~/orderwitness/intake.db \
  --allowlist ~/.config/orderwitness-intake/allowlist.json \
  --app-client-id YOUR_CLIENT_ID --app-key ~/.config/orderwitness-intake/app.pem
```

For each commit a captured delivery names, it asks GitHub for a token limited to that repository and Contents read,
and downloads the commit's archive. The archive is kept only if:
- its header names that commit;
- it is within the bounds: 64 MiB to download, 256 MiB unpacked, 20,000 entries;
- every entry is a plain file, directory or symlink that stays inside the tree.

The tree is kept read-only beside the ledger, in `intake.db.snapshots/`, under its digest:

```text
commit 3f2a9c41d0b7 of repository 812345678: snapshotted: 41 files
  tree /Users/you/orderwitness/intake.db.snapshots/7dff3aca…
```

A job replays the incident against that tree (step 8). A refusal is tried again by the next `ow snapshot`, so granting
a missing permission is enough. An archive of the wrong commit, or one over a bound or holding an entry that could escape, is
recorded and not tried again.

Backups leave the trees out. If a recorded tree is missing, `ow snapshot` downloads it again and keeps it only if its
digest is the recorded one. The archive is `git archive`'s view of the commit, so files marked `export-ignore` in
`.gitattributes` are not in it. To delete a tree, first make it writable (`chmod -R u+w`).

## 8. Run the delivery as a job

A job runs on the image you approved for the repository
([ADR 0037](../decisions/0037-jobs-from-deliveries.md)). Build the project's guest image from its locked
dependencies, as for any recipe, and note its ID (`docker image inspect --format '{{.Id}}' TAG`). Then write
`~/.config/orderwitness-intake/profiles.json`, listing every file the image's dependencies were built from with its
SHA-256 (`shasum -a 256 requirements.txt`):

```json
{"projects": [{"repository_id": 812345678, "repository": "you/your-project",
  "image": "sha256:3b4f…",
  "dependencies": {"requirements.txt": "9c1e…"}}]}
```

The image is named by its ID, never a tag: a rebuilt image gets a new ID, so the profile always names exactly what
you approved. Then run the delivery:

```bash
uv run ow investigate --delivery 0b7c… --ledger ~/orderwitness/intake.db \
  --profiles ~/.config/orderwitness-intake/profiles.json
```

It takes the delivery's incident and its commit's snapshot from the ledger, checks each against its recorded digest,
and runs the job on the approved image, in the same ledger. If the commit changed a listed dependency file, it refuses
and names the file: build an image from the new file, approve it in the profile, and run it again. Every other option
of `ow investigate`, such as a model, works as for any job, and the claim goes to the verifier the same way.

### Steps 6 to 8 as deliveries arrive

Instead of running the three commands by hand, leave a worker running beside the listener
([ADR 0040](../decisions/0040-delivery-worker.md)):

```bash
uv run ow work --ledger ~/orderwitness/intake.db \
  --allowlist ~/.config/orderwitness-intake/allowlist.json \
  --profiles ~/.config/orderwitness-intake/profiles.json \
  --app-client-id Iv23li… --app-key ~/.config/orderwitness-intake/app.pem --every 60
```

Every 60 seconds it fetches what was recorded, snapshots each new commit, and runs the job of each delivery your
profiles admit, through the same code as steps 6 to 8.

- With `--pull-secret-file ~/.config/orderwitness-intake/webhook-secret` each pass first pulls new deliveries from the
  App's log, as `ow pull` does, so the worker needs no listener beside it.
- A delivery waiting for you to approve an image or a new dependency file is reported once and taken up on a later
  pass once you have.
- The worker never asks a model and never publishes: step 9 stays yours.
- Only one worker runs per ledger; a second exits at once.
- A worker started again skips every job that ended, saying how many, and resumes any it finds cut short.
- Without `--every` it makes a single pass and exits.

Each replay leaves what the test printed beside its receipt, and that can include the project's values. Remove it once
it is a week old, for example daily from your own scheduler
([ADR 0044](../decisions/0044-guest-output-expires.md)):

```bash
uv run ow purge --ledger ~/orderwitness/intake.db --remove
```

## 9. Publish a finding as a check

A finding becomes a check only after you accept its bundle and approve the exact check it renders to. First record
your decision, then approve:

```bash
uv run ow review BUNDLE --decision accepted --reason "reproduced locally"
uv run ow approve-check BUNDLE --public-key verifier.pub --ledger ~/orderwitness/intake.db \
  --approver "your name" --hours 24
```

`approve-check` prints the check (its title, digest and every line of its summary) and records your approval of that
digest for 1 to 168 hours. The check is rendered from the signed verdict alone, so the same bundle always gives the
same check. Approving again replaces the earlier approval, so a shorter one ends it sooner. Then post it:

```bash
uv run ow publish-check BUNDLE --public-key verifier.pub --ledger ~/orderwitness/intake.db \
  --allowlist ~/.config/orderwitness-intake/allowlist.json \
  --app-client-id YOUR_CLIENT_ID --app-key ~/.config/orderwitness-intake/app.pem
```

The check appears on the commit the verdict names, and only there. Its conclusion is always neutral, so it never
passes or fails the commit.

- Just before posting, the command asks GitHub whether the commit is still on the branch its failed run was tested
  on. If a force-push has dropped it, nothing is posted, the command says so, and the approval stays in force: if the
  commit returns to the branch, run it again. A branch that has been deleted counts only if the commit reached the
  default branch ([ADR 0043](../decisions/0043-checks-follow-their-branch.md)).
- A finding that did not come from a recorded delivery, such as one from `ow capture`, names its branch with
  `--branch`.
- It is posted once: running `publish-check` again says `already published`. If GitHub's answer is lost, the command
  stops with exit status 3. Running it again first looks for the check on the commit and records it as `found`
  instead of posting a second one.
- `ow status --ledger ~/orderwitness/intake.db --checks` lists every approval and what was posted.

## Shown on a real repository

This guide was followed on [`professor3333/orderwitness-demo`](https://github.com/professor3333/orderwitness-demo):

- once, from a failed CI run to a neutral check on its commit; the record, with every command's output, is in
  [results/github-app-demonstration](../../results/github-app-demonstration/README.md);
- in a later run, which took a red run from the App's delivery log with nothing listening
  ([results/pull-intake](../../results/pull-intake/README.md));
- in another, which withheld an approved check while a force-push had dropped its commit, then posted it once the
  commit was back ([results/force-push](../../results/force-push/README.md)).

## What each answer means

| Answer | Status | When |
|:--|:--|:--|
| recorded | 202 | A completed, failed `workflow_run` of the approved repository, with its head in that repository |
| ignored | 200 | A `ping`, a run that did not fail, a run attempt another delivery already recorded, or another event of an approved installation, such as the `check_suite` and `installation` events GitHub sends an App unasked |
| refused | 400, 401, 403, 409, 413 | A bad signature (401, not stored), an installation or repository not on the allowlist, a fork's run (403), a malformed body (400), a known delivery ID with another body (409), or a body over 1 MiB (413, not read) |

## Stopping

Ctrl-C stops the listener. Deliveries GitHub sends while it is stopped fail on GitHub's side, and GitHub does not
send them again by itself; redeliver them from the App's Advanced tab once it runs again.

Ctrl-C, or `SIGTERM`, stops the worker once its current step is done; a second Ctrl-C stops it at once, and a job cut
short resumes from the ledger when the worker runs again.
