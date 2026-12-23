# ADR 0046: Guests run under the engine's default seccomp profile, less fourteen syscalls

- **Status:** Accepted
- **Date:** 2026-12-23
- **Builds on:** [ADR 0002](0002-container-isolation-for-replays.md)

## Context

Replays run under the container engine's default seccomp profile. ADR 0002 lists this as a gap, and the blueprint
asks for a restricted syscall profile ([#187](https://github.com/professor3333/OrderWitness/issues/187)). A boundary
probe checks only that some filter is active.

The engine here is Docker 29.8.2. Its built-in profile is moby's `profiles/seccomp/default.json`, vendored at
`docker-v29.8.2`. It denies by default with `EPERM`. Because the runner drops every capability, the rules that need a
capability never apply. The profile then allows 361 syscalls without condition, a few more with argument filters, such as
`clone`, `personality` and `socket`, and three more on any kernel from 4.8: `ptrace`, `process_vm_readv` and
`process_vm_writev`. This machine's engine runs kernel 7.2.

The risk of a narrower profile is breaking real incidents. The guests run Python 3.6 to 3.12 and pytest 3.5 to 9,
with native extensions such as numpy, pandas, lxml, gevent and uvloop. A syscall refused to one of them would kill or
change a trial and look like a setup failure.

## Decision

**Guests run under a profile derived from that default by removing fourteen syscalls** from every rule that allows
them. Each is refused with the default's `EPERM`.

| Syscalls | What they reach | Why a replay does without them |
|:--|:--|:--|
| `ptrace`, `process_vm_readv`, `process_vm_writev` | another process's memory and execution | a test run inspects no other process; the default allows them on any kernel from 4.8 |
| `io_setup`, `io_submit`, `io_getevents`, `io_pgetevents`, `io_pgetevents_time64`, `io_destroy`, `io_cancel` | the kernel's native asynchronous I/O | CPython uses none; no locked package is built on it (no `caio` or `libaio` binding in any lock) |
| `vmsplice` | splicing user memory into a pipe | CPython has no binding for it |
| `remap_file_pages` | a deprecated memory-mapping call | emulated by the kernel since Linux 3.16, and unused |
| `name_to_handle_at` | file handles, the first half of `open_by_handle_at` | the second half already needs a capability |
| `fanotify_mark` | filesystem-wide notification marks | `fanotify_init` already needs a capability, so a mark has nothing to attach to |

This is a deny list on top of a reviewed default, not an allowlist recorded from the guests. Recording what 76
incidents and 16 bundles call would need the kernel's audit log inside the engine's VM, read from a privileged
container. A union recorded that way would also hold only what these suites happened to call. Removing calls that a
Python test run has no use for gives a smaller, explainable change, and a measurement can check it.

**The upstream file is kept verbatim, and the profile is derived from it in code.**

- `images/seccomp/moby-default-docker-v29.8.2.json` is moby's file at that tag (Apache-2.0), pinned by its SHA-256.
- `orderwitness.sandbox.seccomp` holds the fourteen names and the derivation.
- The derived profile ships in the package as `guest-seccomp.json`. A test fails unless it equals the derivation of
  the pinned upstream file.
- [ATTRIBUTION.md](../../ATTRIBUTION.md) credits moby and states the modification.

**The runner passes it on every container**: replays, tool runs and scripts alike, with
`--security-opt=seccomp=<profile>`. The engine CLI reads the file on the host. Nothing in the guest can see or change
it.

**A boundary probe shows the narrowing.** A test that reads its own memory with `process_vm_readv` gets `EPERM` in the
guest. It succeeds under the engine default, and it fails without isolation.

**The measurement decides.** Before this is merged, every benchmark incident is confirmed again in containers under
the new profile, and `make reproduce` replays every published bundle. A trial that fails only under the new profile is
a finding. Its syscall is put back, with the reason recorded here.

## Alternatives considered

- **An allowlist recorded from the guests.** This is the most restrictive option, but recording needs a privileged
  container to read the VM's kernel log. A suite's next test could also call something the recording never saw, and
  that would turn a reproducible incident into a setup failure.
- **Keep the default.** It is a reviewed profile, and the capability rules already remove most of the dangerous calls.
  But the blueprint asks for a restricted profile, and the default leaves process inspection open on every current
  kernel.
- **Remove more, such as SysV and POSIX message queues, or `memfd_create`.** Python libraries do use them
  (`multiprocessing`, `posix_ipc`, JIT and sandboxing libraries), and the gain is smaller. They stay.
- **Fetch the default at run time.** Guests and runners are offline, and the engine has no command that prints its
  built-in profile.

## Consequences

- Every container the runner starts has the narrower profile. A host whose engine rejects a custom profile fails
  closed: the container is not created, which is an infrastructure error.
- A custom profile replaces the engine's default; it is not merged with it. An engine upgrade therefore changes nothing
  that guests may call, including a call a newer runtime starts to need. Following a newer default means deriving the
  profile again from that version's file, and amending this ADR.
- A project that needs one of the fourteen calls cannot be replayed until this ADR is amended for it.

## Amendments

- **2026-12-23: measured; no syscall is put back** ([results](../../results/guest-seccomp/README.md)).
  - At `3fe5f2e`, all 76 benchmark incidents were confirmed under the profile: 72 in a run two at a time, and the 4
    others when run again one at a time. Every trial that fell short did so through time on a loaded machine: 6 hit
    the 15 s limit, and one timing-dependent failure did not happen. Run the same way under the engine default, one of
    the four lost a trial to time as well.
  - All 16 published bundles reproduced under the profile, on a GitHub-hosted runner (Linux, x86_64) and on this
    machine (macOS, arm64), so the restore, sham and transfer arms ran under it.
  - The locked set's 12 negative controls keep their kind under it. 11 drew byte-identical incidents, and
    pyTrnsysType's published incident still passes; its re-draft differs for the reason the locked set's page gives.
  - No trial in any run failed with another signature, a setup error or a collection error.
