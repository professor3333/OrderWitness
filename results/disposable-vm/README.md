# Replays in the disposable VM

`ow vm-run` gives a command a fresh virtual machine as its container engine ([ADR 0056](../../docs/decisions/0056-a-disposable-vm-for-each-run.md),
[guide](../../docs/operations/disposable-vm.md)). Two questions: does the replay boundary hold inside it, and do the
published claims get the same verdicts there?

[ACTUAL RESULT, 2027-01-02] **Yes, wherever the image can run.** All 90 container and security tests passed inside the
VM on a hosted Linux machine. On an Apple M1, 16 of the 18 published claims gave the published verdict, with the same
count of outcomes in every arm. The other two name an amd64 image, which the VM cannot run there.

## The published claims, on an Apple M1

- **What ran:** the 18 candidates of [`separate-verifier/`](../separate-verifier/README.md), one after another in one
  sealed VM, with the code of commit `aab0240`. They name the same incident, polluter, handle and source tree as the
  [published claims](../signed/README.md).
- **Who signed:** a throwaway key, under the developer's account. So this compares two places to run a replay, not two
  verifiers, and the signed files are not published. [`claims.json`](claims.json) has each verdict, its seed, and each
  arm's outcomes.
- **How long:** 222 s for the 18, after 21 s to clone, boot, seal and load nine images
  ([record](claims-run.json)).

| | Claims | Controls |
|:--|:--|:--|
| Same verdict as published, and the same outcomes in all five arms | 8 of 9 | 8 of 9 |
| Image cannot run there (pyMeterBus, amd64) | 1 | 1 |

**The two that could not run showed a fault.** Their container started and its program did not, so each trial counted as
invalid, and the verifier signed *inconclusive* for claims it had not tested. That is what `claims.json` records. Since
then such an image stops the run with exit status 3, and nothing is signed. `ow confirm` and `ow-verifier verify` did so
when pyMeterBus's claim was tried again in the VM after the fix.

## The boundary, on hosted Linux

[Run 53260637782](https://github.com/professor3333/OrderWitness/actions/runs/53260637782) of the `vm` workflow, at
`aab0240`, on `ubuntu-24.04` with KVM:

- **A host that cannot keep its shares read-only is refused.** With Ubuntu's own `virtiofsd` 1.10.0 the seal reported
  "shares is writable, not read-only", and the command never ran. The rest ran with 1.13.3.
- **90 of 90 container and security tests passed** in one sealed VM, in 302 s ([record](hosted-tests-run.json)). They
  include the 19 boundary probes and the hostile project.
- **`ow doctor` found no failure** in the VM, and the canary's 13 items were as the runner sets them
  ([record](hosted-doctor.json)). It warned of 15.3 GiB of memory.
- **An image's ID changed on loading.** The runner's engine, 28.0.4, keeps images with the `overlay2` driver; the VM's,
  29.10.2, uses the containerd image store. The same image was `bc44f3d0…` on one and `be5d6f70…` on the other. A claim
  frozen in one VM was then verified in another, mechanism supported, with all 15 outcomes.

## What it does not show

- The VM is optional. Every other published result was measured without it.
- Nothing here tries to escape the container. The tests show that the boundary's settings hold and that the VM is
  sealed, not that an escape would be contained.
