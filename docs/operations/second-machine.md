# Reproducing the published evidence on a second machine

Every published verdict was produced on one development machine (macOS, arm64). A second, clean machine that
reproduces them is a release gate: it shows the results do not depend on that machine's state, caches or images.

## What the run proves

`make reproduce` starts from nothing but this repository and does, for every published evidence bundle:

1. download each upstream project at its recorded revision, and refuse it unless the archive's SHA-256 and the
   extracted tree's digest match the recipe;
2. build the guest image from the recipe's hash-locked requirements (for linux/amd64 when the recipe says so);
3. replay the bundle's five arms, three fresh trials each, with the published verifier key pinned, and compare the
   outcome with the signed verdict.

Eight bundles are published: four mechanisms supported and four order-witness-only controls (partial verdicts). The
release gate asks for at least three, including a partial one.

## No second computer? Use a GitHub-hosted runner

The `reproduce` workflow runs `make reproduce` on a fresh x86_64 Linux runner that GitHub creates for the job and
discards afterwards ([ADR 0010](../decisions/0010-hosted-reproduction-runner.md)). It runs every Monday on `main`,
and whenever it is started by hand.

**When to run it:**
- before tagging a release (required for v1);
- after any change to `recipes/`, `results/bundles/`, `results/signed/`, the guest image or the replay code;
- after GitHub announces a new runner image, if you want to know the evidence survives it.

**How to run it**, from the GitHub website: open the repository's **Actions** tab, choose **reproduce**, press
**Run workflow**, keep the branch on `main` and confirm. Or from a terminal:

```bash
gh workflow run reproduce.yml --ref main      # start a run on main
gh run list --workflow reproduce.yml -L 1     # find its ID
gh run watch <run-id>                         # follow it until it ends
gh run download <run-id> -n reproduction -D reproduce/hosted-<run-id>   # git-ignored
```

A green run means every bundle reproduced and `ow doctor` found nothing failed on the runner, including the canary
in two of the images the run built. Both tables are on the run's summary page, and the artifact also holds
`doctor.json`. Publish the run by
copying its `summary.json`, unchanged, into [`results/reproduction/`](../../results/reproduction/) as
`<date>-github-hosted.json` (`-2`, `-3` for later runs that day). It already records the run URL, commit and runner
image.

The run is started from the owner's account, so it is a clean machine, not an outside reviewer. The steps below are
for anyone who can run it on their own computer.

## Requirements

- macOS or Linux, with about 10 GB of free disk.
- A running Docker-compatible engine: Docker Desktop, Docker Engine or OrbStack. `docker version` must print a
  server version.
- `git` and [uv](https://docs.astral.sh/uv/).
- Network access to GitHub, PyPI and Docker Hub for the downloads and image builds. The replays themselves run with
  networking disabled.
- **Best:** a different architecture from the original (an Intel Mac or an x86_64 Linux machine). The parse_it and
  identixone-python images have only been built on arm64, so this run also tests the recipes on amd64.

## Steps

```bash
git clone https://github.com/professor3333/OrderWitness.git
cd OrderWitness
uv sync --frozen
uv run ow doctor
make reproduce
uv run ow doctor --image orderwitness-guest:parse_it-886d7de
```

`ow doctor` must report no `fail`. Before the run it checks the engine and the guests' seccomp profile; after it, a
canary inside one of the images it built reports the replay boundary from the guest's side. A warning for an engine
running as root or a machine below the blueprint's minimum does not stop the run. The first run downloads and builds
for a few minutes. Optionally, run `make check` to run the full test suite,
including the container tests, on that machine.

## Reading the result

The run ends with a table and exits with status 0 only if every bundle reproduced:

```text
bundle                                       signed                replayed              status
identixone-python-claim-IDENTIXONE_VERSION   mechanism_supported   mechanism_supported   reproduced (rebuilt image)
...
reproduced 16 of 16 bundles
```

- **`reproduced (rebuilt image)`** is the expected result: image IDs are local to the machine that builds them, so a
  second machine always rebuilds.
- **`different`** means the replay reached another verdict. Keep `reproduce/` and report it: that is a real finding.
- **`not_prepared`** means a source or image could not be prepared, with the reason on the next line (for example,
  a dependency without a wheel for that architecture). Nothing was replayed for it.
- **`bundle_rejected`** means a bundle failed its integrity checks. That should never happen on a fresh clone.

## Sending the result back

`reproduce/summary.json` records the operating system, architecture, Python and engine versions, and every bundle's
outcome. It holds no usernames or paths. Share that file (and `reproduce/*.replay.json` if any bundle did not
reproduce), and it will be published under [`results/reproduction/`](../../results/reproduction/) next to the
development machine's rehearsal.
