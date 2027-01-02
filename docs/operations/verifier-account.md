# Running the verifier under its own account

The controller (`ow`) proposes claims; the independent verifier (`ow-verifier`) accepts them and signs the verdict
([ADR 0005](../decisions/0005-independent-signing-verifier.md)). So far both ran as the same macOS user, so only the
key's file permissions and the code's import boundary separated them, and `ow check` says so on every verdict. This
guide makes the separation real.

The project's own published verdicts stay as they are: its maintainer decided against a second account on the one
machine they use ([ADR 0057](../decisions/0057-the-verifier-shares-the-developers-account.md)). The guide is for
anyone who wants the separation.

There are two ways. A second machine is the stronger one.

## Option A: a dedicated account on this Mac

This separates the verifier from the controller *process*. An administrator can still read any file with `sudo`,
so it does not separate the verifier from the machine's owner.

1. **Create a standard account**, not an administrator: System Settings › Users & Groups › Add User, with the
   account name `owverifier`. Or in Terminal:

   ```bash
   sudo sysadminctl -addUser owverifier -fullName "OrderWitness Verifier" -password -
   ```

   Log in to it once, so macOS finishes creating its home folder.
2. **Give it a container engine.** Log in as `owverifier`, start Docker Desktop or OrbStack, and run
   `docker version`; it must print a server version. Container engines on macOS run per user, so this account needs
   its own. If your engine cannot run for this account while you use your own, use Option B.
3. **Install the tools and the code as `owverifier`:**

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh     # or use an existing /opt/homebrew/bin/uv
   git clone https://github.com/professor3333/OrderWitness.git
   cd OrderWitness && uv sync --frozen
   ```
4. **Create the verifier's key as `owverifier`**, and publish only the public half:

   ```bash
   uv run ow-verifier init
   uv run ow-verifier public-key > /Users/Shared/orderwitness-verifier.pub
   ```
5. **Check the separation.** Replace `YOURNAME` with your own account name (`id -un` in your account prints it):

   ```bash
   uv run ow-verifier doctor --controller-user YOURNAME
   ```

   Every line must be `ok`. The check fails if the verifier runs as the same account as the controller, if the key
   or its directory is readable by anyone else, or if the engine does not answer.
6. **Copy the images.** A candidate names its image by ID, and a new account's engine starts empty. Building the recipe
   again gives another ID, so copy the image itself. In your account:

   ```bash
   docker save -o /Users/Shared/orderwitness/images.tar orderwitness-guest:TAG
   ```

   Then, as `owverifier`, run `docker load -i /Users/Shared/orderwitness/images.tar`.
7. **Use it.** From your account, freeze a candidate as usual and copy it, with the project tree, somewhere the
   verifier can read, for example `/Users/Shared/orderwitness/`. The verifier refuses a tree that differs from the
   candidate, so a shared copy is safe. Then, as `owverifier`:

   ```bash
   uv run ow-verifier verify --candidate /Users/Shared/orderwitness/candidate.json \
     --project /Users/Shared/orderwitness/workspaces/PROJECT --out /Users/Shared/orderwitness/verdict.json
   ```

   Back in your account, `ow check --public-key /Users/Shared/orderwitness-verifier.pub ...` verifies the verdict.
   It no longer prints the note about being signed under your own account, because the verdict records the
   verifier's uid.

## Option B: a separate machine as the verifier

A second computer gives the strongest separation: different hardware, a different owner session and a key that
never exists on the controller's machine. It can be the same machine used for
[reproduction](second-machine.md):

1. Follow the requirements and the first three steps of the reproduction guide.
2. Run `uv run ow-verifier init` there, and `uv run ow-verifier doctor`.
3. Copy a frozen `candidate.json` to it, fetch the project at the candidate's revision (the recipe's fetch steps, or
   `make reproduce` for the published ones), and run `ow-verifier verify`. Bring back `verdict.json` and the public
   key.

## What changes for published results

Verdicts signed by a new key are new verdicts: the published ones stay signed by the development machine's key
`4f921ebf…`. The published claims can be verified again and those verdicts published beside the originals, with the new
public key. A candidate whose image no longer exists has to be frozen again first, against an image built from the same
recipe.

[`results/separate-verifier/`](../../results/separate-verifier/README.md) has the 18 published claims ready for this,
with a script that does steps 3 to 7 in one go. Two verifiers that agree are stronger evidence than one.
