# Examples

`env_polluter.incident.json` describes an incident in the bundled synthetic project
[`tests/fixtures/projects/env_polluter`](../tests/fixtures/projects/env_polluter): one test leaks an environment
variable and a later test expects it to be absent. It is the quickest way to try every command end to end.

```bash
docker build -f images/guest/Containerfile --build-arg LOCK=py312-pytest9.2.txt \
  -t orderwitness-guest:py312-pytest9.2 tests/guests

uv run ow collect --project tests/fixtures/projects/env_polluter \
  --container orderwitness-guest:py312-pytest9.2
uv run ow confirm --project tests/fixtures/projects/env_polluter \
  --incident examples/env_polluter.incident.json --container orderwitness-guest:py312-pytest9.2
uv run ow witness --project tests/fixtures/projects/env_polluter \
  --incident examples/env_polluter.incident.json \
  --polluter test_settings.py::test_enables_feature_flag --container orderwitness-guest:py312-pytest9.2
```

The fixture is our own code, so its revision is a placeholder of zeros and its provenance is `reconstructed`. For a
real third-party incident, see the [parse_it case study](../docs/case-studies/parse_it.md).
