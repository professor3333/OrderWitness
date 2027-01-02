# ADR 0002: Replays run in locked-down disposable containers

- **Status:** Accepted
- **Date:** 2026-12-01

## Context

Every replay executes a project's test suite, which is arbitrary code. OrderWitness must run reviewed historical
snapshots of other people's repositories without those tests reaching the network, the host's files or credentials,
or leaving state behind for the next replay. The trust model is reviewed repositories, not hostile pull requests.

The target design is a disposable Linux VM on the developer's machine with unprivileged containers inside it, with
the source read-only, no network, dropped privileges, resource limits and a kill timer. The development machine runs
macOS, where containers already run inside a lightweight Linux VM (OrbStack). CI runs on Linux runners with Docker.

## Decision

Replays run through `ContainerRunner`, which drives any engine with a `docker`-compatible CLI. Each trial gets a
fresh container from a locally built image, with:

- `--network=none`, `--read-only` and a size-limited, `nosuid,nodev` tmpfs at `/tmp`;
- the project and the recorder inputs bind-mounted read-only, plus one writable directory for the event stream;
- a fixed unprivileged user (uid 10001), `--cap-drop=ALL`, `no-new-privileges` and the engine's default seccomp
  profile;
- `--cpus=2`, `--memory=1536m` with swap disabled, `--pids-limit=128`, and `--init` for signal handling;
- only an explicit environment. The host environment reaches the `docker` client, never the container;
- `--pull=never`: guest images are built once from a digest-pinned base and a hash-locked requirements file
  installed with `--no-deps`, and replays never fetch anything;
- the container is created with its own bounded engine call before the timed run starts (`docker create`, then
  `docker start --attach`). On timeout it is killed by name, because killing the client does not stop it, and it
  is always removed (see the amendment below).

The boundary is verified from inside the guest. A probe project holds one test per boundary, each attempting what the
boundary forbids or reading the kernel's view of a limit. A negative control runs the same probes without isolation
and asserts that they fail. CI runs these tests and fails rather than skips when no engine is available. Unit tests
pin every flag of the `docker create` command line.

## Consequences

- Third-party snapshots can be replayed with a tested, reproducible boundary, and every receipt records the
  content-addressed image ID it ran in.
- Container startup adds roughly a second to each trial, which counts against the verifier's time reserve.
- Known gaps against the target design, to be closed before untrusted workloads or a published release:
  - The engine is rootful Docker inside a VM (OrbStack on macOS, the runner VM in CI), not rootless containers.
    *(Optional since 2027-01-02: `ow vm-run` uses a rootless engine; see the amendments.)*
  - The VM is shared across runs rather than disposable per job, and there is no VM-level kill timer yet. *(Optional
    since 2027-01-02, in the same way.)*
  - The writable output directory is a host bind mount without a disk quota. The tmpfs is limited, but a test could
    still write to the output directory until the host disk fills. *(Closed 2026-12-23; see the amendments.)*
  - The seccomp profile is the engine default, not a profile restricted to what pytest needs. *(Narrowed 2026-12-23
    by fourteen syscalls, a deny list rather than a recorded allowlist; see the amendments.)*
  - Guest images are pinned and locked but not yet scanned or signed. *(Inventoried and scanned 2026-12-23, not
    signed; see the amendments.)*

## Alternatives considered

- **Firecracker microVM per replay.** The strongest isolation and the long-term target on Linux hosts, but it needs
  KVM, which is not available on the macOS development machine or standard CI runners. *(Hosted Linux runners have it:
  the `vm` workflow has used it since 2027-01-02.)*
- **gVisor or another user-space kernel runtime.** Compatible with this design as an engine option; deferred until a
  Linux host is part of the setup.
- **Rootless Podman.** Drop-in through the `docker`-compatible CLI. Deferred, not rejected.
- **Keep the local runner only.** Rejected for third-party code: it provides freshness, not isolation.

## Amendments

- **2026-12-07: create the container before the timed run.** Replays first used one timed `docker run`. When a
  timeout fired while the engine was still creating the container (slow under amd64 emulation and right after
  image builds), the kill and the removal found nothing, and the engine then finished creating a container that
  nobody removed. It never started, so nothing ran, but it leaked, and it surfaced as a failing "no container left
  behind" test after a screening session. Twelve runs with startup-length timeouts on an emulated image reproduced
  it once. The runner now creates the container in a separate bounded call, so the engine knows it before the
  timeout clock starts, and times only `docker start --attach`. The same twelve runs leave nothing behind. A
  container that never starts and writes no events is reported as an infrastructure error. `--rm` is gone: the
  runner removes every container itself, after reading whether it started.
- **2026-12-22: a run killed outright leaves its container.** The runner removes each container it creates in a
  `finally` block, which never runs in a controller killed by `SIGKILL` or stopped by the host for memory. Its
  container stays, in whatever state the kill found it: the job killed during a replay in the cancellation
  demonstration left one that was created but never started ([results](../../results/cancellation/README.md)).
  `ow sweep` lists the containers under the run label that are older than any run still going could own, an hour by
  default and never under a minute, and `--remove` removes them; it removed that one. A younger leftover cannot be
  told from a live run's container, so it waits. Nothing sweeps on its own: a run does not sweep before it starts.
- **2026-12-23: a bounded output directory** ([#186](https://github.com/professor3333/OrderWitness/issues/186)). The
  gap "the writable output directory is a host bind mount without a disk quota" is closed without a quota.
  - The runner creates, empty and writable, only the files the recorder writes: `events.jsonl`, and `state.json` for a
    capture. The directory itself is read-only, so the guest cannot add a file.
  - `--ulimit fsize` caps every file the guest writes at the scratch size, 512 MiB by default. A run can therefore
    write at most two such files to the host. Nothing changes in `/tmp`, where no file could outgrow the tmpfs anyway.
  - A tool run, which writes nothing there, gets an empty read-only directory.
  - The controller refuses an event stream over 64 MiB instead of reading it into memory, and an empty file counts as
    no output, as a missing one did.
  - Two probes show it from inside the guest: a new file in `/ow/out` is refused, and the file size limit is the
    scratch size. Both fail without isolation, so all 18 probes hold inside and 15 fail outside.
  - On this engine, writing past the limit was checked by hand: it fails with `EFBIG` and leaves the file at the
    limit.
- **2026-12-23: every recipe image is inventoried, and the inventories are scanned**
  ([ADR 0045](0045-guest-image-inventory-and-scan.md), [#189](https://github.com/professor3333/OrderWitness/issues/189)).
  - The gap "guest images are pinned and locked but not yet scanned" is closed for the 86 recipe images.
  - Each has a CycloneDX inventory beside its recipe, read from inside the image under this ADR's boundary. A test
    keeps it tied to the recipe's base, lock and Containerfile.
  - The first OSV scan found advisories in every image, both in locked packages and in the base images' `pip`,
    `setuptools` and `wheel` ([results](../../results/image-scan/README.md)). A finding informs an image's approval
    and does not block it. The boundary in this ADR, not the absence of advisories, is what protects the host.
  - The images are still not signed. Nothing reads an approval yet, and the intake profile pins an image ID.
- **2026-12-23: a seccomp profile narrowed from the engine default**
  ([ADR 0046](0046-guest-seccomp-profile.md), [#187](https://github.com/professor3333/OrderWitness/issues/187)).
  - Every container now runs under the engine's default profile less fourteen syscalls. They are process inspection
    (`ptrace`, `process_vm_readv`, `process_vm_writev`), native asynchronous I/O, `vmsplice`, `remap_file_pages`,
    `name_to_handle_at` and `fanotify_mark`.
  - The gap is narrowed, not closed as a recorded allowlist would close it: ADR 0046 explains why it is a deny list.
  - A new probe reads its own memory with `process_vm_readv`. The guests' profile refuses it, the engine default
    allows it, and it fails without isolation, so 19 probes hold inside and 16 fail outside.
  - Every benchmark incident was confirmed again under the profile, and every published bundle reproduced under it on
    a hosted runner. No trial failed because of the profile ([results](../../results/guest-seccomp/README.md)).
- **2027-01-02: a disposable VM with a rootless engine, for those who ask for it.** `ow vm-run` runs a command with a
  fresh, sealed virtual machine as its container engine and deletes the machine afterwards
  ([ADR 0056](0056-a-disposable-vm-for-each-run.md)). This runner is unchanged: it talks to whichever engine
  `DOCKER_HOST` names. Without `ow vm-run`, the first two gaps above are as they were.
