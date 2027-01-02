# ADR 0057: The verifier shares the developer's operating-system account

- **Status:** Accepted
- **Date:** 2027-01-02
- **Deviates from the blueprint,** which asks for a separate operating-system identity

## Context

[ADR 0005](0005-independent-signing-verifier.md) made the verifier a separate program with its own key, and left its
operating-system account to deployment. An account was prepared on 2026-12-30: a guide, a separation check in
`ow-verifier doctor`, and the 18 published claims [frozen again](../../results/separate-verifier/README.md) with a
script that verifies them. Creating it needs an administrator at the machine.

The project has one maintainer and one machine. A second account there would keep the signing key from the developer's
own processes, but the same person would administer both, and an administrator can read any file.

## Decision

**The published verdicts stay signed under the developer's account, and no second account is created.** Issue
[#74](https://github.com/professor3333/OrderWitness/issues/74) is closed as not planned. Milestones 1 and 4 no longer
wait for it, and their status says that it was left out.

**The guide, the separation check and the prepared claims stay.** Someone else who runs OrderWitness can still give the
verifier its own account or its own machine. `ow check` keeps saying when a verdict was signed under the checker's own
account.

## What separates the verifier today

- It is another program, behind an import boundary that CI checks: nothing outside it imports its key or its signing
  service, and it imports neither the controller's command line nor a model provider.
- It does not take the controller's word: it checks the source tree and the image itself, draws its own seed, and runs
  all fifteen trials again in fresh containers.
- It has its own key, in a directory that only the account's owner can read.

## What that does not stop

- **Any program running as the developer can read the key and sign a false verdict.** So a signature shows that a
  verdict was not changed since it was signed. It does not show that the controller could not have made it.
- Guest code is not such a program. It runs in a container with no network, and no directory of the key's is mounted
  there.

**What to trust instead is the replay.** `ow replay` runs a bundle's fifteen trials again on the reader's machine and
compares the outcomes, so what it shows does not rest on who held the key. The hosted reproduction does that for every
published bundle on a clean machine, every week and for each release.

## Alternatives considered

- **Create the account anyway.** It would close the first gap above for the developer's ordinary processes, at the cost
  of a second login, a second container engine and a second copy of every image. Not worth it for one maintainer.
- **Sign in a hosted workflow.** Rejected. The key would have to be a repository secret, and workflows here read none.
- **Keep the issue open.** Rejected. It would show as unfinished something that is decided.
