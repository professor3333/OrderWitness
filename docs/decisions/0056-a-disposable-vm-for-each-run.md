# ADR 0056: A disposable virtual machine for each run, with a rootless engine inside

- **Status:** Accepted
- **Date:** 2027-01-02
- **Builds on:** [ADR 0002](0002-container-isolation-for-replays.md), [ADR 0046](0046-guest-seccomp-profile.md),
  [ADR 0048](0048-doctor.md)

## Context

ADR 0002 runs every replay in a locked-down container and lists what that leaves open against the blueprint's design.
Two gaps are still there. The engine runs as root, and the virtual machine under it is shared by everything the
developer runs, stays up for weeks and has no kill timer. A test that escaped its container would be root in a machine
that holds other projects' containers and has the host's home directory mounted.

The blueprint asks for a disposable Linux VM on the developer's own hardware, with rootless containers inside it.

A trial on the development machine, an Apple M1, answered whether that is practical with [Lima](https://lima-vm.io)
2.3.2, which starts Linux VMs through Apple's Virtualization framework on macOS and through KVM on Linux:

- cloning a stopped VM took 0.1 s and booting the clone 7 s;
- a rootless Docker engine ran inside it, with the CPU, memory and process limits the runner sets in force;
- all 13 items of `ow doctor`'s canary held;
- nine guest images kept their content IDs when loaded from an archive, so a frozen candidate, which names its image by
  ID, stays valid. *(Only between engines that keep images the same way; see "Image IDs" below.)*

It also showed that an ordinary Lima VM is no boundary on its own. Its user has `sudo` without a password, and it
reaches the internet.

## Decision

**Two commands.** `ow vm-build` builds one base VM and stops it. `ow vm-run -- COMMAND` runs COMMAND on the host with a
fresh clone of that base as its container engine, and deletes the clone when COMMAND ends. COMMAND is anything that
runs replays: `ow confirm`, `ow investigate`, `ow-verifier verify`, `ow replay`. Nothing in the runner changes. It
still talks to an engine with a `docker` command line, now through `DOCKER_HOST`, and every flag of ADR 0002 still
applies inside.

**The base is pinned.** Its template, shipped in the package, names the cloud image by digest, the Debian packages by a
snapshot date, and the engine's static archives by SHA-256. The base's name carries the template's digest, so a changed
template is a different base. No project code ever runs in the base, and it is the only VM with a network.

**A clone is sealed before any project code runs.** One root-owned script, called once after boot:

- drops every packet out of, into and through the VM except on loopback, for connections already open, for DHCP, and for
  the host's own SSH;
- starts a timer that powers the VM off at the run's limit plus two minutes, whatever happened to the process that
  started it;
- tries, as root, to write to each read-only share, and reports whether the host refused;
- removes the user's `sudo` rights, which also puts the first two out of its reach.

The seal is then checked from the VM's user: `sudo` refused, a connection refused at once by the VM itself, the timer
active. A clone that fails any of the four checks is deleted and the run fails. Images are loaded, and COMMAND starts,
only after it.

**A read-only share has to be read-only on the host's side.** Root in the VM can remount a share writable, so the option
alone proves nothing. macOS refuses the write itself. On Linux, `virtiofsd` does from version 1.13; an older one leaves
it to the guest, and the seal then fails. The template names virtiofs as the only way to share, because Lima otherwise
falls back to sshfs, whose own documentation warns that a compromised guest may reach host directories nobody shared.

**What the clone shares with the host** is the directories named with `--share`, read-only, and one scratch directory
made for the run, which is COMMAND's `TMPDIR`. The runner already writes its inputs and outputs under `TMPDIR`, so it
needs nothing else. The home directory, the SSH agent, the user's SSH keys and proxy settings are not shared, no port of
the VM is forwarded, and the host's loopback services are not reachable from it: the seal refuses them like any other
address, and on macOS the host does too.

**Two limits.** `--limit SECONDS`, 30 minutes by default, stops COMMAND and deletes the VM from the host. The timer
inside is the one that still works when the host process was killed.

**A VM left by a killed run is removed by the next one.** Each run holds a lock on its own clone for as long as it
lives. A clone whose lock nobody holds belongs to no live run, so the next `ow vm-run` deletes it. A container's owner
cannot be told that way, which is why `ow sweep` goes by age.

**`--json FILE` records the run:** the template's digest, the versions of Lima, the engine and the kernel, each check of
the seal, and how long each step took. It names no path.

**Image IDs can change on loading.** The VM's engine uses the containerd image store, as the development machine's does,
so the trial's IDs stayed the same. On a hosted Linux runner with an older engine, the same image had one ID outside the
VM and another inside. A candidate frozen outside then names an image the VM does not have, and the verifier signs
nothing. Freezing in the VM avoids it, because one archive gets one ID in every clone: the `vm` workflow freezes a claim
in one clone and has it verified in another.

**Measured** in [`results/disposable-vm/`](../../results/disposable-vm/README.md): the container and security tests inside
the VM on hosted Linux, and the published claims inside it on the development machine.

## What it does not do

- **Make unreviewed code safe.** The trust model stays reviewed repositories. An escape now lands as an unprivileged
  user, in a VM with no network that is about to be deleted, and would need a second flaw to reach the host. That is
  better, not proof.
- **Bound what an escaped process writes to the scratch directory.** Inside a container the runner's file-size limit
  applies. Outside it, the scratch directory is the host's disk.
- **Run amd64 images on Apple silicon.** The VM has no emulation. The recipes that need it still run on the developer's
  own engine.
- **Build images.** The clone has no network. An image is built by the developer's engine and passed in with
  `docker save` and `--images`.
- **Become the default.** The container tests, the hosted runner and the verifier account's kit keep the engine they
  have. Choosing the VM is a matter of putting `ow vm-run --` in front.

## Alternatives considered

- **Firecracker or Kata, one VM per container.** Stronger still, and a fresh kernel per trial, but both need Linux with
  KVM, and the development machine is a Mac.
- **Apple's `container`, one VM per container on macOS.** The closest to the ideal here. It is not a Docker-compatible
  engine, so it would need its own runner with its own flags, tested only on a Mac, and CI could not run it.
- **gVisor inside the present VM.** It takes the shared kernel away from a container, but leaves the rootful engine and
  the long-lived VM.
- **A rootless engine in a second long-lived VM.** One boot saved per run, and state carried from one run to the next.
  A clone costs 7 s, which is less than one slow replay.
- **Removing `sudo` in the base.** Lima itself needs it while a VM boots, so the base would not start. It is removed
  once the clone is up.
