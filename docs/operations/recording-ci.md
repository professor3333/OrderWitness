# Recording a project's CI run

When a CI job fails and a rerun passes, the order that failed is usually gone. The recorder keeps it: run the job's
pytest with the recorder loaded, keep its event stream when the job fails, and `ow capture` turns that stream into an
incident ([ADR 0033](../decisions/0033-captured-incidents.md)). This guide is for a project you maintain.

## 1. Run the job's tests with the recorder

The recorder is one file with no dependencies, written for Python 3.6 and later. CI tests it with pytest 3.0, 4.6 and
6.2, and with a current one. It runs under the project's own interpreter, so nothing else from OrderWitness is installed
into the job. Fetch the copy from a release tag and check its SHA-256, so the job runs exactly the file that was
reviewed:

```yaml
      - name: Fetch the OrderWitness recorder
        run: |
          curl -fsSL -o "$RUNNER_TEMP/ow_recorder.py" \
            https://raw.githubusercontent.com/professor3333/OrderWitness/v0.15.0/src/orderwitness/recorder/guest/ow_recorder.py
          echo "260a5879c3d56dd56ddd56a02e5820ba0a5ae35c0bf2cf95520a2df853a7aa75  $RUNNER_TEMP/ow_recorder.py" \
            | sha256sum --check -

      - name: Test
        env:
          PYTHONPATH: ${{ runner.temp }}
          PYTHONHASHSEED: "0"
        run: python -m pytest -p ow_recorder --ow-events "$RUNNER_TEMP/ow-events.jsonl"

      - name: Keep the recorded order
        if: failure()
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        with:
          name: orderwitness-events
          path: ${{ runner.temp }}/ow-events.jsonl
          retention-days: 7
```

- **Keep the job serial.** With `-n` (pytest-xdist), every worker writes to the same file, the per-worker order is
  lost, and `ow capture` answers `missing_worker_order`. Record the serial job, or add a serial one.
- **Add to `PYTHONPATH`** if the job already sets it; the recorder's folder only needs to be on the path.
- **Install the project in editable mode** (`pip install -e .`) if its package lives under `src/`, or put `src` on
  `PYTHONPATH`. Replays do not install the project, so the recorder names the project directories the run imported from
  and the incident keeps them ([ADR 0050](../decisions/0050-source-roots.md)). A regular install imports a copy from
  `site-packages`, which no replay has. This needs the recorder of 0.13.0 or later.
- **A project that looks up its own installed version** also needs `pip install .` or `pip install -e .` in the job. The
  recorder notes the name and version, and replays show the package as installed
  ([ADR 0054](../decisions/0054-the-projects-own-metadata.md)). This needs the recorder of 0.15.0 or later. A pytest
  plugin the project registers through its own entry point is not loaded in a replay.
- **Tests that read `sys.argv` do not see the recorder.** It removes its own options before the project's code loads, and
  replays of the captured incident show such tests a bare command line
  ([ADR 0051](../decisions/0051-command-line-tests-see.md)). This also needs the recorder of 0.13.0 or later.
- **`PYTHONHASHSEED` is optional.** With a fixed seed the incident records it and replays use the same one. Without
  it, the incident records none, and a failure that depends on hash order may not replay.
- **The stream holds node IDs, phases and failure signatures**, never test output or variable values. Failure
  signatures carry a file and line and a digest of the message, not the message itself.

## 2. Capture the incident

Download the stream from the failed run and give `ow capture` the repository and the commit the run tested:

```bash
gh run download RUN_ID --repo OWNER/REPO -n orderwitness-events
gh run view RUN_ID --repo OWNER/REPO --json headSha --jq .headSha
uv run ow capture --events ow-events.jsonl \
  --repository https://github.com/OWNER/REPO --revision HEAD_SHA --out incident.json
```

The incident is the run's first failing test and every test that ran before it. When there is none, the command
says why:

| Code | What to change |
|:--|:--|
| `missing_worker_order` | Record a serial job |
| `incomplete` | The job was killed or timed out before pytest finished; nothing to capture from this run |
| `collection_error` | Fix the module that fails to collect |
| `first_test` | The first test failed; there is no earlier test to blame |
| `no_signature` | The failure happened outside the project's own files, so a replay cannot match it |
| `predecessor_not_clean` | A test before the failure skipped or failed; replays count only orders whose earlier tests passed |
| `no_failure` | No test failed under the recorder |

## 3. Confirm it

`ow confirm --project SOURCE --container IMAGE --incident incident.json` replays the victim alone and the captured
order, three times each, where `SOURCE` is the project's source at that commit and `IMAGE` an approved image built
from a reviewed recipe. A captured incident that confirms is ready for `ow search`, `ow investigate` and the
verifier.

When the project's App sends its deliveries to `ow serve` ([guide](github-app.md)), the listener already records
which run failed on which commit; fetching its stream from that run comes next.
