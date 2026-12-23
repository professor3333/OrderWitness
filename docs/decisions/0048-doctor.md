# ADR 0048: `ow doctor` checks a machine before it runs jobs, and the boundary from inside a guest

- **Status:** Accepted
- **Date:** 2026-12-23
- **Builds on:** [ADR 0002](0002-container-isolation-for-replays.md),
  [ADR 0015](0015-local-inference.md), [ADR 0046](0046-guest-seccomp-profile.md)

## Context

The blueprint's deploy check is that `uv sync --frozen` and `ow doctor` succeed on a clean install. Its risk register
answers isolation drift with canaries run on upgrades. The verifier has `ow-verifier doctor`, for its key and its
account. The controller has nothing of the kind.

As it stands, a job finds out that the engine is down only at its first replay. A model's pin is checked only when a
server starts on it. Worse, an engine update that changed the replay boundary is found only by the container tests,
and those need the development dependencies and build their own image, so a deployment does not run them. This
machine's engine is updated with OrbStack, outside the project's control.

## Decision

**`ow doctor` runs a fixed list of checks and reports each as `ok`, `warn` or `fail`.** Exit status 0 means nothing
failed, and 1 means something did. A warning names a known gap or a machine below the blueprint's minimum, and does
not fail. `--json FILE` writes the checks as JSON.

**The engine.**
- It must answer `docker version` within 20 s. If it does not, nothing else that needs it is tried.
- Its security options must include seccomp, which the guests' profile needs.
- An engine that is not rootless is a warning, the gap ADR 0002 lists.

**The guests' seccomp profile** must be the file this build ships, by SHA-256. The digest is pinned beside the
profile, and a unit test keeps the pin and the file in step.

**`--image IMAGE` runs a canary inside the boundary.** It may be given more than once. A standard-library script runs
in the image through the runner's own `run_script`, under the same flags as every replay. It reports from inside the
guest, and every item must be as the runner sets it:

- the guest's user ID and group (10001);
- no effective capabilities;
- `no_new_privs` set;
- seccomp in filter mode;
- `process_vm_readv` refused with `EPERM`, which tells the guests' profile from the engine's default;
- the root filesystem and the project directory refusing writes, and `/tmp` taking one;
- no network interface but loopback, and no name resolution;
- the process and memory limits.

The script needs only Python 3.6 or later, the oldest guest. It sends no packet: it reads the interfaces and asks the
resolver, which has nothing to ask.

**`--weights PATH` checks a local model's weights against its pin.** It may be given more than once. The file is
matched to a pin by name, and its size and SHA-256 must be the pin's. `llama-server --version`, or the binary that
`--llama-server` names, must report the pin's build.

**The machine.** A machine below the blueprint's minimum is a warning: less than 16 GiB of memory, or less than 25 GiB
free under the home directory.

## What it does not do

- **Qualify a project's timing.** The blueprint admits a profile only if its measured warm p95 lets 15 replays fit the
  verifier's reserve. `ow confirm` measures a project's replay times. Admission by them waits until profiles are more
  than one image per repository.
- **Probe what only a replay shows.** The bounded output directory and the file size limit are probed by the container
  tests (`tests/integration/container/test_boundary.py`), which a deployment can run from a clone.
- **Check the verifier.** `ow-verifier doctor` does, under the verifier's own account.

## Alternatives considered

- **Run the container tests on the deployment.** They need pytest and the development dependencies, which the wheel
  does not install, and they build an image of their own instead of checking the images a deployment uses.
- **A shell script beside the guides.** It could not be tested in CI, and it would not travel with the wheel.
- **Check the boundary from the host with `docker inspect`.** That shows the flags the engine was given, not what the
  guest gets. The canary sees what the guest sees, which is what an engine update could change.

## Consequences

- After an engine update, `ow doctor --image <an image in use>` shows whether the boundary still holds before any work
  is admitted.
- A pin whose weights or runtime drifted is found before a server is started on it.
- The canary is one more script that runs inside guests. It is kept as small as the inventory reader and has its own
  tests.
