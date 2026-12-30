# Declared before the verifier's account exists

Written on 2026-12-30, before any of these candidates ran under a separate account.

## What will run

The nine claims and nine controls of [`results/signed/`](../signed/README.md), once each, by
[`verify-all.sh`](verify-all.sh) at the commit that adds this file. The verifier runs under a new account with its own
key and its own container engine, and draws its own schedule seeds.

The candidates were frozen again. A candidate names its image by ID, and eight of the nine original images were since
rebuilt from the same recipes, which gives them new IDs. The incident, polluter, handle and source tree of every
candidate equal the published one's; only ColonyScanalyser's two are unchanged.

## Expected

- The separation check passes: the verifier's uid differs from the controller's.
- The nine claims: mechanism supported. The nine controls: order witness only. These are the published verdicts.

## How it is judged

- Every signed verdict is published, whatever it says.
- A verdict that differs from the published one, and has a trial that timed out, is repeated once. Both are published.
- Any other difference is a disagreement between two verifiers. It is published as one, and is not repeated away.

## Already seen

The script was rehearsed once under the controller's own account, with a throwaway key, on parse_it's claim and control
only. They gave mechanism supported and order witness only. The separation check failed there, as it should. Those two
verdicts are discarded.

## What this will not show

The same person administers both accounts, and an administrator can read any file. The images come from the
controller's engine. So this separates the verifier from the controller's process, and not from the machine's owner.
