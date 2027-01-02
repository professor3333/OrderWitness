# The published claims, verified under a separate account

[PROPOSED] The 18 claims in [`results/signed/`](../signed/README.md) were signed under the same operating-system account
as the controller ([#74](https://github.com/professor3333/OrderWitness/issues/74)). This folder holds what a verifier
under its own account needs to check them again. **It has not run**, and nothing here is a verdict.

The maintainer has since decided against a second account on their one machine
([ADR 0057](../../docs/decisions/0057-the-verifier-shares-the-developers-account.md)). The declaration and the script stay
for anyone who runs a verifier of their own.

- [`DECLARED.md`](DECLARED.md): what will run, what is expected, and how a disagreement is published.
- [`candidates/`](candidates/): the 18 claims, frozen again. Only the image ID can differ from the published candidates.
- [`verify-all.sh`](verify-all.sh): the script the verifier's account runs. It creates that account's own key, checks
  the separation, loads the images and verifies every candidate.

The [account guide](../../docs/operations/verifier-account.md) says how to set the account up.
