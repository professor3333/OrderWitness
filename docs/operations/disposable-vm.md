# Running replays in a disposable VM

`ow vm-run` gives a command a virtual machine of its own as its container engine, and deletes the machine when the
command ends ([ADR 0056](../decisions/0056-a-disposable-vm-for-each-run.md)). The engine inside is rootless. Before
anything of a project's is in it, the VM is cut off from every network, gives up `sudo`, and is set to power itself off.

It is optional. Every command works as before on the engine you already have. The trust model does not change either:
**reviewed repositories only**.

## Once: install Lima and build the base

You need [Lima](https://lima-vm.io) 2.3 or later, about 5 GiB of free disk, and a `docker` command line. On Linux you
also need KVM, QEMU and `virtiofsd` 1.13 or later. On a Mac, no step needs administrator rights.

```bash
brew install lima            # or unpack a release archive and pass --limactl PATH
uv run ow vm-build
```

The build downloads a Debian cloud image, a few packages and the container engine, each pinned, and takes a few
minutes. Run it again after an update that changes the VM's template: `ow vm-run` says when there is no base for the
version you have, and the new base replaces the old one.

## Each time: put `ow vm-run` in front

The VM has no network, so it cannot build or download an image. Save the ones the command needs from your own engine:

```bash
docker save -o parse_it.tar orderwitness-guest:parse_it-886d7de
```

Then name the directories to share, the archives to load, and the command:

```bash
uv run ow vm-run --share workspaces/parse_it --images parse_it.tar -- \
  uv run ow confirm --incident benchmark/public/parse_it-envvar.json \
    --project workspaces/parse_it --container orderwitness-guest:parse_it-886d7de
```

The command itself runs on your machine, with your files. Only its containers run in the VM.

**To sign a claim in the VM, freeze it in the VM too.** A candidate names its image by ID, and an image can get another
ID when it is loaded, because engines keep images in one of two ways. The VM's engine uses the newer one, the containerd
image store. Loaded from an engine that uses it too, an image keeps its ID; from an older engine it does not, and
`ow-verifier verify` then stops with "image … is not available locally" and signs nothing. The same archive gets the same
ID in every VM, so this works from either:

```bash
uv run ow vm-run --images parse_it.tar -- uv run ow freeze --project workspaces/parse_it \
  --incident benchmark/public/parse_it-envvar.json \
  --polluter test/test_prase_it.py::BaseTests::test_envvar_defined_false_upper_case \
  --handle env:TEST_ENV --container orderwitness-guest:parse_it-886d7de --out candidate.json
uv run ow vm-run --share workspaces/parse_it --images parse_it.tar -- \
  uv run ow-verifier verify --candidate candidate.json --project workspaces/parse_it --out verdict.json
```

To see what a guest gets there, run the boundary check the same way:

```bash
uv run ow vm-run --images parse_it.tar -- uv run ow doctor --image orderwitness-guest:parse_it-886d7de
```

It should say that the engine runs rootless, which is a warning on an ordinary engine.

## What can go wrong

| It says | What to do |
|:--|:--|
| there is no base VM for this version yet | `uv run ow vm-build` |
| `limactl` could not be run | Install Lima, or pass `--limactl PATH` |
| the clone is not sealed: shares is writable | On Linux, `virtiofsd` is older than 1.13 and cannot keep a share read-only. Install a newer one |
| the clone is not sealed, for another reason | Nothing of the project ran. Delete the base's directory under `~/.cache/orderwitness/vm/lima` and build it again. If it repeats, [report it](../../SECURITY.md) |
| image … is not available locally | The archive is missing from `--images`, or holds another tag. For a candidate, which names an ID: freeze it in the VM too, as above |
| invalid mount config: bind source path does not exist | The command mounts a directory that `--share` does not name |
| stopped at the limit | Give `--limit` more seconds. The command was interrupted, so a ledger it was using can be resumed |
| this engine cannot run the image, which is built for another processor | The VM does not emulate one. Run an amd64 image on your own engine, or on an x86-64 machine |

If `ow vm-run` itself is killed, its VM powers off within two minutes of the limit, and the next `ow vm-run` deletes
it. To remove everything, including the base, delete `~/.cache/orderwitness/vm` while no run is going.
