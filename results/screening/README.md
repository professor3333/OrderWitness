# Screening the iPFlakies dataset: pre-registered batches

[ACTUAL RESULT, 2026-12-06 to 2026-12-21] All 155 positions of the pre-registered screening order,
screened in order with none skipped, in fifteen batches of ten and a last batch of five, under the protocol in
[ADR 0008](../../docs/decisions/0008-pre-registered-screening.md) and its dated amendments. Position 86 repeats
position 52's repository and revision, so it is recorded as a duplicate, and 154 repositories were screened.

## Primary result

**71 of 154 screened repositories reproduced at least one recorded pair.** A pair counts only when its drafted incident
passed `ow confirm`: the victim passed alone, and the reconstructed order failed with the target signature, in every
fresh trial.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../docs/assets/screening-dark.svg">
  <img alt="Where the 154 screened repositories went, one square per repository in screening order: 71 reproduced; 24 order not confirmed, where the pair reproduced but the drafted order was never clean or ran too long; 14 pair could not be tested, because a test fails alone or runs too long; 36 could not build or collect; 9 source unavailable." src="../../docs/assets/screening-light.svg" width="100%">
</picture>

| Positions | Screened | Reproduced |
|:--|--:|--:|
| 0–9 (2026-12-06) | 10 | 2 |
| 10–19 (2026-12-07), with scratch copies | 10 | 6 |
| 20–29 (2026-12-08), with scratch copies | 10 | 6 |
| 30–39 (2026-12-08), with scratch copies | 10 | 4 |
| 40–49 (2026-12-09), with scratch copies | 10 | 4 |
| 50–59 (2026-12-09), with scratch copies | 10 | 5 |
| 60–69 (2026-12-15), with scratch copies | 10 | 5 |
| 70–79 (2026-12-16), with scratch copies | 10 | 6 |
| 80–89 (2026-12-16), with scratch copies | 9 | 2 |
| 90–99 (2026-12-16), with scratch copies | 10 | 2 |
| 100–109 (2026-12-17), with scratch copies | 10 | 2 |
| 110–119 (2026-12-19), with scratch copies | 10 | 7 |
| 120–129 (2026-12-19), with scratch copies | 10 | 6 |
| 130–139 (2026-12-21), with scratch copies | 10 | 5 |
| 140–149 (2026-12-21), with scratch copies | 10 | 6 |
| 150–154 (2026-12-21), with scratch copies | 5 | 3 |
| **All** | **154** | **71** |

Positions 80–89 count nine: position 86 is a duplicate and is left out of the yield.

The later batches ran under the scratch-copy amendment, adopted after the first batch and before the second began.
The batches differ in their repositories too, so the difference between batches does not measure the amendment, and
whether any of the later batches' repositories needed a scratch copy was not tested.

### First batch, positions 0–9

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 0 | `surycat/tukio` | source unavailable | the repository no longer exists on GitHub |
| 1 | `scikit-hep/scikit-hep` | victim fails alone | it writes a file into the working directory, which is the read-only project mount (built for amd64: two dependencies have no arm64 wheels) |
| 2 | `wilfredinni/coo` | victim fails alone | it needs the live Twitter API; guests are offline |
| 3 | `tjdevries/easy_python_requirements` | unsupported Python | declares only Python 3.4 and 3.5; the recorder needs 3.6 or newer |
| 4 | `WCraaS/wcraas_common` | **reproduced** | environment variables; confirmed 3/3 and 3/3 |
| 5 | `mtik00/yamicache` | collection failed | its pinned pytest 3.2.1 rejects the runner's `--rootdir` option |
| 6 | `runwayml/model-sdk` | not confirmed | the pair reproduced, but a sampled unrelated test fails even alone, so no trial of the order was clean |
| 7 | `hypoport/python-aws-dataclasses` | not confirmed | the pair reproduced, but four sampled tests between polluter and victim each clean the state |
| 8 | `Cornices/cornice.ext.swagger` | **reproduced** | shared state inside the library, not the environment; confirmed 3/3 and 3/3 |
| 9 | `Gsllchb/DotDot` | not confirmed | every pair reproduces alone, but all four tests pollute each other, so no order has a clean polluter |

### Second batch, positions 10–19

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 10 | `omersaraf/IOCynergy` | not confirmed | all three pairs reproduce, but 6 of the 11 sampled tests between polluter and victim each rescue the victim; five of them reinitialize the library's global container |
| 11 | `aitgon/wopmars` | not confirmed | the pair reproduces (the polluter leaves an output file the victim checks for), but one of the four sampled tests between them rescues the victim |
| 12 | `daknuett/ljson` | **reproduced** | two of three pairs confirmed; the third pair's order contains a test that rescues it |
| 13 | `Osirium/vcdriver` | **reproduced** | built for amd64: `cffi` 1.11.5 has no arm64 wheel |
| 14 | `weka-io/easypy` | **reproduced** | all three victims confirmed |
| 15 | `kade-robertson/config-better` | **reproduced** | all three victims confirmed |
| 16 | `Varkal/chuda` | **reproduced** | with the project's own pins, including pytest 5.0.1 |
| 17 | `jounderwood/django-hug` | **reproduced** | both victims confirmed |
| 18 | `isnok/data-pypes` | unsupported Python | declares only Python 2.7, 3.4 and 3.5 |
| 19 | `MiCHiLU/fanstatic-tools` | unsupported Python | declares only Python 2.6, 2.7, 3.2 and 3.3 |

### Third batch, positions 20–29

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 20 | `waqasbhatti/authnzerver` | **reproduced** | both victims confirmed |
| 21 | `Teamworksapp/pydbvolve` | **reproduced** | both victims confirmed with the first of forty recorded polluters |
| 22 | `dreid/yunomi` | unsupported Python | declares only Python 2.6, 2.7 and 3.3 |
| 23 | `epsagon/epsagon-python` | **reproduced** | all three victims confirmed; built for amd64: `backports-zoneinfo` 0.2.1 has no arm64 wheel |
| 24 | `python-odin/odinweb` | invalid run | the only recorded polluter fails even alone, so no pair run has a clean predecessor |
| 25 | `cesar-rodriguez/terrascan` | **reproduced** | with the project's pytest pin, 6.0.1; the suite has three tests |
| 26 | `coinbase/coinbase-commerce-python` | **reproduced** | all three victims confirmed |
| 27 | `ganehag/pyMeterBus` | **reproduced** | built for amd64: `pycryptodome` 3.7.3 has no arm64 wheel |
| 28 | `chaosmail/python-fs` | unsupported Python | declares only Python 2.6 to 3.5 |
| 29 | `stateya/m3u-dump` | source unavailable | the repository no longer exists on GitHub |

### Fourth batch, positions 30–39

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 30 | `ozzywalsh/metcli` | **reproduced** | both victims confirmed, with the project's own pytest 4.1.1 |
| 31 | `santoshphilip/eppy` | collection failed | its pytest pin, 3.4.2, cannot start with the attrs release the cutoff resolves (attrs removed `convert` in 19.2) |
| 32 | `daliclass/rxpy-backpressure` | not confirmed | the first polluter fails alone; with the other two the pair reproduces, but the reconstructed orders run for about 15 seconds, the confirmation limit, and time out even on the retry |
| 33 | `stackify/stackify-api-python` | invalid run | every one of nine pairs runs longer than the 60-second draft limit |
| 34 | `Windsooon/cherry` | invalid run | the only recorded polluter fails alone; built for amd64: matplotlib 3.2.2 has no arm64 wheel |
| 35 | `cr0hn/aiotasks` | build failed | `booby-ng` 0.8.4 cannot be built with the cutoff's setuptools (`use_2to3` was removed); the fallback, Python 3.5, is unsupported |
| 36 | `djrobstep/logx` | **reproduced** | one of three victims confirmed; the other two orders pass |
| 37 | `thegetty/crom` | **reproduced** | all three victims confirmed |
| 38 | `Stratoscale/skipper` | invalid run | the only recorded polluter fails alone under Python 3; the project's own tests run on Python 2.7 |
| 39 | `ohke/sqs-polling` | **reproduced** | with the `Pipfile.lock` pins, including pytest 5.2.1 |

### Fifth batch, positions 40–49

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 40 | `dmuhs/mythx-cli` | collection failed | its pinned Jinja2 2.11.2 cannot import with MarkupSafe 2.1.0, released two days before the cutoff |
| 41 | `samuelduchesne/pyTrnsysType` | not confirmed | the pair reproduces, but a sampled test between polluter and victim rescues it; built for amd64 (shapely needs GEOS) |
| 42 | `mrob95/Breathe` | build failed | `dragonfly2` needs `evdev`, published only as source that needs a compiler, on arm64 and amd64 |
| 43 | `sjoerdk/anonapi` | **reproduced** | with the versions its development requirements pin, including pytest 5.4.3 |
| 44 | `huashengdun/webssh` | **reproduced** | one of three victims confirmed; the other two orders give a different failure |
| 45 | `rochefort-lab/fissa` | **reproduced** | built for amd64: on arm64, shapely installs without the GEOS library |
| 46 | `vitalk/flask-apify` | unsupported Python | declares only Python 2.7 and 3.3 to 3.5 |
| 47 | `dowjones/tokendito` | **reproduced** | both victims confirmed |
| 48 | `willvousden/ptemcee` | pair not collected | its pinned pytest 3.8 names the tests `Tests::()::name`, not the recorded `Tests::name` |
| 49 | `max-k/flask-multi-redis` | unsupported Python | declares only Python 2.6, 2.7, 3.4 and 3.5 |

### Sixth batch, positions 50–59

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 50 | `mehdisadeghi/clashogram` | **reproduced** | the polluter sets the `LANG` environment variable |
| 51 | `Vnet-as/myr-base` | **reproduced** | with the second polluter; the first fails alone |
| 52 | `Parsely/serpextract` | invalid run | the only recorded polluter fails alone: it needs a cache another test fills; built for amd64 |
| 53 | `bmweiner/skillful` | unsupported Python | declares only Python 2.7 and 3.5 |
| 54 | `mfreeborn/fastapi-sqlalchemy` | not confirmed | both pairs reproduce, but 6 of the 8 sampled tests between polluter and victim rescue the victim |
| 55 | `Poogles/limitediterables` | **reproduced** | one victim; the other two fail alone on tight timing windows |
| 56 | `sushobhit27/multiindex` | **reproduced** | all three victims confirmed |
| 57 | `ivanprjcts/sdklib` | build failed | `lxml` 3.6.0 has no wheel for Python 3.6 and needs a compiler, on arm64 and amd64 |
| 58 | `Rickecr/PyGraph` | not confirmed | the class's tests share one graph, so drawn orders keep failing unrelated tests; two polluters fail alone |
| 59 | `microsoft/knack` | **reproduced** | all three victims confirmed, with the project's pytest 5.3.5 |

### Seventh batch, positions 60–69

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 60 | `hefnawi/json-storage-manager` | invalid run | the only recorded polluter fails alone (`set_item` returns `True` where it expects a failure) |
| 61 | `kenkundert/engfmt` | **reproduced** | all three victims confirmed |
| 62 | `bwohlberg/sporco` | **reproduced** | one victim, in a 405-test suite |
| 63 | `eukaryote/uberdict` | collection failed | the project's pinned pytest 3.1.3 predates the runner's `--rootdir` option |
| 64 | `pierrepo/autoclasswrapper` | invalid run | the only recorded polluter fails alone: the statistics file it writes differs from the reference file |
| 65 | `AshtonUPS/Py-MI-PS` | source unavailable | the repository and its owner's account are gone |
| 66 | `yukinotenshi/pydeploy` | build failed | `psutil` 5.4.8 has no Linux wheel and needs a compiler, on arm64 and amd64 |
| 67 | `maboualidev/PyJsonFriendly` | **reproduced** | one victim |
| 68 | `jamesevickery/l293d` | **reproduced** | all three victims confirmed, with the project's pytest 3.5.0 |
| 69 | `Netflix-Skunkworks/policyuniverse` | **reproduced** | both victims confirmed, collecting one test file as the CI does |

### Eighth batch, positions 70–79

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 70 | `ECSHackWeek/impedance.py` | **reproduced** | both victims confirmed, on the amd64 retry |
| 71 | `LGSInnovations/jupyter-sigplot` | **reproduced** | both victims confirmed |
| 72 | `clapeyre/h5nav` | collection failed | the package reads its own installed metadata at import, and the runner tests the checkout without installing it |
| 73 | `JGoutin/compilertools` | **reproduced** | one victim |
| 74 | `dvc94ch/pykicad` | collection failed | the project's own lock pins pytest 3.4.0 with attrs 19.3.0, and that pytest cannot start with it |
| 75 | `cbornet/python-httpproblem` | **reproduced** | all three victims confirmed |
| 76 | `vilkasgroup/Verifone` | **reproduced** | one victim, with no service credentials |
| 77 | `nMustaki/debinterface` | collection failed | the project's frozen pytest 3.0.3 predates the runner's `--rootdir` option |
| 78 | `teamhide/pythondi` | **reproduced** | one victim |
| 79 | `agile4you/bottle-neck` | unsupported Python | declares only Python 3.4 and 3.5 |

Every reproduced pair confirmed with its first sorted polluter, and no confirmation needed a retry. Two choices
were set before their builds and are recorded in ADR 0008's resolution notes: compilertools' optional `x86cpu` was
left out (the tests skip without it, and it has no Linux wheel), and jupyter-sigplot's `typing` backport too, after
a first lock that kept it failed to build.

### Ninth batch, positions 80–89

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 80 | `DusanMadar/PySyncDroid` | **reproduced** | one victim |
| 81 | `jpoullet2000/atlasclient` | not confirmed | all three pairs reproduce, but 7 of the 9 sampled tests between polluter and victim clean the state |
| 82 | `holzkohlengrill/SCout` | not confirmed | the pair reproduces, but 5 of the 11 sampled tests between them clean the state |
| 83 | `summa-tx/riemann` | not confirmed | all nine pairs reproduce, but 4 or 5 of the 9 sampled tests between them clean the state |
| 84 | `ConSou/devtracker` | **reproduced** | all three victims confirmed |
| 85 | `securenative/securenative-python` | invalid run | the only recorded polluter fails even alone |
| 86 | `Parsely/serpextract/` | duplicate | the same repository and revision as position 52, spelled with a trailing slash |
| 87 | `d4nuu8/krllint` | unsupported Python | declares only Python 3.5 |
| 88 | `dmytrostriletskyi/accessify` | not confirmed | all three pairs reproduce, but 3 of the 4 sampled tests between them clean the state |
| 89 | `dgellerup/laminar` | collection failed | the tests' `conftest.py` imports a module that downloads a CSV file at import, and guests have no network |

Both reproduced repositories confirmed with their first sorted polluter, and no confirmation needed a retry. Position
86 was found while listing the batch, before any of it was screened; ADR 0008's dated amendment records it as a
duplicate. Six of the seven repositories that got as far as a pair run saw a pair reproduce; in four of them, every
reconstructed order brought in tests that clean the state. The cleaning tests were found by running each sampled
test alone between the polluter and the victim.

### Tenth batch, positions 90–99

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 90 | `earthreader/libearth` | unsupported Python | declares Python 2.6 to 3.5 |
| 91 | `workenvoy/firestore` | not confirmed | both pairs reproduce, but 28 of the 77 tests skip without the network, and every drawn order kept skipping some after three redraws |
| 92 | `JakubTesarek/colltools` | **reproduced** | one victim |
| 93 | `dmarkey/aiopylimit` | collection failed | its pinned pytest 3.4.2 rejects the runner's `--rootdir` option |
| 94 | `voytekresearch/fooof` | not confirmed | all five pairs reproduce, but every reconstructed order passes: a sampled test rescues the victim |
| 95 | `kivio/pysllo` | unsupported Python | declares Python 2.6 to 3.5 |
| 96 | `matlink/gplaycli` | invalid run | the only recorded polluter downloads from Google Play, so it fails alone without the network |
| 97 | `JBielan/py_ev` | **reproduced** | one victim |
| 98 | `heavenshell/py-autodoc` | not confirmed | all nine pairs reproduce, but in every order one of the 11 sampled tests between polluter and victim cleans the state |
| 99 | `ElementAI/greensim` | source gone | the repository returns 404; its owner, an organization, still exists |

Both reproduced repositories confirmed with their first sorted polluter, and no confirmation needed a retry. One rule
was set before its draft and is recorded in ADR 0008's resolution notes: py-autodoc's CI runs only `tests`, but every
recorded victim is in `examples`, so the whole tree was collected. Five of the six repositories that got as far as a
pair run saw a pair reproduce, and three of those five lost the incident to the reconstructed order:
- at py-autodoc, one sampled test cleans the state in every order;
- at fooof, a sampled test rescues the victim in every order. In four orders the rescuer sits between the polluter and
  the victim. In the fifth it is `test_param_jitter`, the victim's second recorded polluter, drawn before the first
  one; run before it, it alone makes the victim pass;
- at firestore, the skipped tests come from the project's `online` mark, which skips a test unless the network is up
  and a Firebase configuration is set. The drafter counts a skipped unrelated test as not clean, as it does a failing
  one.

The full reasons, environments, image IDs and every pair's outcome are in [`records.jsonl`](records.jsonl). Each
attempt's dependency input and hash-locked resolution are in [`attempts/`](attempts/).

### Eleventh batch, positions 100–109

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 100 | `sgaynetdinov/py-vkontakte` | **reproduced** | one victim |
| 101 | `oskar456/dzonegit` | victim fails alone | its session fixture runs `git`, which the guest image does not have |
| 102 | `Erik-White/ColonyScanalyser` | collection failed | the package lives only under `src/`, and the guest does not install the project |
| 103 | `jyn514/configparse` | invalid run | both recorded polluters fail alone: each parses the process's command line, which holds the runner's pytest options |
| 104 | `solegalli/feature_engine` | not confirmed | two pairs reproduce, but in each order every sampled test between polluter and victim rescues the victim; the third victim fails alone |
| 105 | `verdan/pyatlasclient` | not confirmed | a fork of #81's repository, 30 commits later; all three pairs reproduce, but 7 of the 9 sampled tests between polluter and victim clean the state, as at #81 |
| 106 | `matheusbsilva/plai` | **reproduced** | one victim; built for amd64 |
| 107 | `ljvmiranda921/pyswarms` | pair not collected | its pinned pytest 3.7.1 names class methods with an instance segment, `::()::`, so no recorded node ID is collected |
| 108 | `attzonko/mmpy_bot` | not confirmed | both pairs reproduce, but 17 of the 35 tests need a live Mattermost server, and every drawn order kept failing some after three redraws |
| 109 | `optiflows/tukio` | source gone | the repository returns 404; its owner, an organization, still exists |

Both reproduced repositories confirmed with their first sorted polluter, and no confirmation needed a retry. Two
rules were set before their drafts and are recorded in ADR 0008's resolution notes:
- a fork that the dataset lists under its own URL is screened as its own repository. pyatlasclient's record names its
  parent, #81, and an incident from it would share the parent's fault family;
- a package found only under `src/` cannot be imported in the guest, which does not install the project, and the
  collection failure is a runner limit (ColonyScanalyser). configparse reaches its `src/` through a symlink at its
  root, so it imports.

Two builds needed the amd64 retry: plai (`pandas` 0.25.3 needs a compiler) and pyswarms (`matplotlib` 3.0.2 needs
the freetype headers). Five of the nine repositories with source saw a pair reproduce, and three of those five lost
the incident to the reconstructed order:
- at feature_engine, each of the four sampled tests between the polluter and the victim rescues the victim on its
  own;
- at pyatlasclient, as at its parent, most sampled tests clean the state; the two that do not are recorded polluters
  of the same victim;
- at mmpy_bot, the behavior tests need a live Mattermost server, so without the network 15 fail in setup and 2 skip.

Three other failures come from how the guest runs a suite rather than from the project: it has no `git` (dzonegit),
it does not install the project (ColonyScanalyser), and it passes the recorder's options on pytest's command line,
which configparse's tests read through `parse_args()` (configparse). plai's repository declares no license; its recipe
records `NONE` ([ATTRIBUTION.md](../../ATTRIBUTION.md)).

The full reasons, environments, image IDs and every pair's outcome are in [`records.jsonl`](records.jsonl). Each
attempt's dependency input and hash-locked resolution are in [`attempts/`](attempts/).

### Twelfth batch, positions 110–119

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 110 | `PyFunceble/domain2idna` | invalid run | all three recorded polluters tried fail alone: they end with standard output closed |
| 111 | `zzzzlzzzz/jackfruit` | **reproduced** | one victim; built for amd64 |
| 112 | `mattdavis90/base10` | **reproduced** | all three victims, with the same polluter |
| 113 | `quantopian/qgrid` | **reproduced** | one victim; built for amd64 |
| 114 | `politeauthority/docker-pretty-ps` | **reproduced** | all three victims, with the same polluter |
| 115 | `washad/PyRedisEasyIO` | source gone | the repository returns 404; its owner's account still exists |
| 116 | `filestack/filestack-python` | **reproduced** | both victims, with the same polluter |
| 117 | `thimic/nodal` | **reproduced** | all three victims, with the same polluter |
| 118 | `irmen/Tale` | **reproduced** | one victim |
| 119 | `PiotrDabkowski/torchpwl` | not confirmed | the pair reproduces with each of the three polluters tried, but the victim passes at the end of every reconstructed order |

**Seven of ten is the highest yield of any batch.** It says nothing about the method: the rules did not change, and
the batches differ in their repositories. All seven confirmed with their first sorted polluter, and no confirmation
needed a retry. Three rules on dependencies were set before the drafts and are recorded in ADR 0008's resolution
notes: locks resolve for the guest's own patch release, an import that came with a dependency is resolved at the
cutoff, and exact versions a CI job installs are the project's pins.

Two builds needed the amd64 retry: jackfruit (`backports.zoneinfo`) and qgrid (`numpy` 1.18.1). The three failures:
- at domain2idna, the recorded polluters fail even alone under pytest 7.0.1, so no pair run is valid;
- PyRedisEasyIO's source is gone;
- torchpwl's tests share one random stream, seeded once when the test module is imported. Where the victim stands in
  that stream decides its result, so each of five other tests tried between the polluter and the victim rescues it.

### Thirteenth batch, positions 120–129

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 120 | `Tencent/QTAF` | **reproduced** | one victim |
| 121 | `wsilva32/poly_decomp.py` | unsupported Python | declares only Python 3.5 and older |
| 122 | `marshmallow-code/flask-smorest` | **reproduced** | all three victims tried, with the same polluter |
| 123 | `Cognexa/plcx` | **reproduced** | all three victims tried, with the same polluter |
| 124 | `econ-ark/HARK` | **reproduced** | the third victim; the first two victims' orders hit the 15-second replay limit |
| 125 | `Alexei-Kornienko/schematics_to_swagger` | **reproduced** | both victims, with the same polluter |
| 126 | `gmggroup/omf` | source gone | the repository exists, but its history was rewritten to one commit, without the recorded revision |
| 127 | `levi-rs/instabrade` | collection failed | the package asks for its own installed version when it is imported |
| 128 | `willforde/urlquick` | not confirmed | the pair reproduces with each of the three polluters tried, but the victim passes at the end of every reconstructed order |
| 129 | `Zabamund/wellpathpy` | **reproduced** | one victim |

Every image built natively for arm64. Three notes were added to ADR 0008 and pushed before the first draft: a revision
that a rewritten history no longer holds is an unavailable source, a `Pipfile.lock` is used over a frozen
`requirements.txt` when the two disagree, and a tox matrix over a dependency's major versions gives the newest one.

- **HARK's tests are slow.** The pairs of its first two victims reproduce, and their drafted orders fail with the target
  under the drafts' 60-second limit. Confirmations allow 15 seconds, and every trial of those orders ran past it, on the
  first try and on the one retry. The third victim's order takes about 8 seconds and confirmed.
- **urlquick's order holds two cleaners.** All three orders have the same four tests between the polluter and the
  victim, and two of them, `test_no_auth` and `test_cleanup_max_age`, each rescue the victim on their own.
- **instabrade** would need the project installed in the guest, like h5nav (#72).

The full reasons, environments, image IDs and every pair's outcome are in [`records.jsonl`](records.jsonl). Each
attempt's dependency input and hash-locked resolution are in [`attempts/`](attempts/).

### Fourteenth batch, positions 130–139

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 130 | `googkit/googkit` | unsupported Python | declares only Python 3.4 and older |
| 131 | `OpenDataServices/lib-cove` | build failed | a dependency of `flattentool` is published only as source that needs a compiler |
| 132 | `cbsinteractive/elemental` | **reproduced** | one victim |
| 133 | `taxpon/pytidy` | **reproduced** | all three victims tried, with the same polluter, on the first Python 3.9 guest |
| 134 | `didix21/mdutils` | **reproduced** | all three victims tried, with the same polluter |
| 135 | `michaelpb/stowage` | collection failed | its pinned pytest, 3.1.2, rejects `--rootdir` |
| 136 | `izar/pytm` | **reproduced** | both victims, with the same polluter |
| 137 | `staffanm/layeredconfig` | not confirmed | the pair reproduces, but 11 tests need an etcd server and fail in every drawn order |
| 138 | `mortele/OccamTools` | **reproduced** | one victim |
| 139 | `benjaminp/six` | not confirmed | the pair reproduces, but 15 tests skip without tkinter, in every drawn order |

Every image built natively for arm64 except lib-cove's, whose one amd64 retry failed the same way. Three notes were
added to ADR 0008 and pushed before the first draft:
- a pinned requirement with no release left before the cutoff is left out when nothing imports it (`codecov`, at 132);
- `python_requires >=3` names no version, while a Dockerfile's base image counts as a declaration (136);
- the first Python 3.9 guest is described (133).

They were pushed at 10:19:42Z as `0f8f76f`. The branch was rebased onto `main` before it merged, which changed the
commit but not the notes.

- **The first Python 3.9 guest.** pytidy's Travis lists `3.9-dev`, which declares 3.9 under the protocol's cap. Its
  guest runs `python:3.9-slim` at 3.9.25, and all three victims confirmed.
- **The host was busy.** The drafts began with a load average of 54, from work outside this project. All eight drafts
  that ran gave clear outcomes, every confirmation passed on the first try, and the five re-confirmations on the recipes'
  images ran at a load of about 7.
- **layeredconfig and six** fail like firestore (#91) and mmpy_bot (#108): the pair reproduces, but too many tests in
  the suite fail or skip in the guest. layeredconfig's need a server that its CI starts, and six's need tkinter, which
  the slim images leave out.
- **The five new incidents are held out.** They were screened after the
  [locked evaluation set](../../benchmark/locked/README.md) was fixed, so none of them joins it, and none has been read
  for its state.

### Fifteenth batch, positions 140–149

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 140 | `joegasewicz/Flask-JWT-Router` | **reproduced** | the first of two victims, on the versions its `Pipfile.lock` pins |
| 141 | `spulec/freezegun` | **reproduced** | both victims, with the same polluter, on an amd64 image |
| 142 | `saga-vcs/saga` | **reproduced** | the second and third victims; the first timed out when run alone |
| 143 | `LeBarbouze/tunacell` | not confirmed | the pair reproduces, but 7 tests fail with PyYAML 6.0 in every drawn order |
| 144 | `ivoire/ReactOBus` | **reproduced** | one victim |
| 145 | `raamana/pyradigm` | **reproduced** | all three victims tried, each with its only polluter |
| 146 | `DanielSank/observed` | **reproduced** | one victim, in a suite of five tests |
| 147 | `eillarra/carbonize` | source unavailable | the repository is gone, although its owner's account remains |
| 148 | `metachris/logzero` | collection failed | its pinned pytest, 3.4.2, cannot start with the cutoff's attrs, as at #31 |
| 149 | `leVirve/dcard-spider` | collection failed | importing the package downloads browser data, and guests have no network |

Every image built natively for arm64 except freezegun's: `backports.zoneinfo`, which `maya` needs, has no arm64 wheel
for Python 3.8, so the one amd64 retry built it. One note was added to ADR 0008 and pushed before the first draft: a
package that only the tests import, and that no file declares, is left out (`scikit-learn`, at 145). It was pushed at
10:49:46Z as `13acecd`. The branch was rebased onto `main` before it merged, which changed the commit but not the note.

- **Two locks that disagree, again.** Flask-JWT-Router commits a `Pipfile.lock` and a frozen `requirements.txt`, which
  pin pytest 5.3.1 and 5.2.2. The `Pipfile.lock` is used, under the note decided at position 123.
- **A pin the CI does not install.** logzero pins pytest 3.4.2 in `requirements_dev.txt`, while tox installs pytest
  unpinned. The pin is used, as at position 31, whose CI also installed pytest unpinned, and the result is the same.
- **tunacell** fails like layeredconfig (#137): the pair reproduces, but too many tests fail in the guest. Here the
  cause is the cutoff itself: PyYAML 6.0, released in October 2021, requires a `Loader` that the tests' fixtures never
  pass.
- **The six new incidents are held out.** Like the fourteenth batch's, they were screened after the
  [locked evaluation set](../../benchmark/locked/README.md) was fixed, so none of them joins it, and none has been read
  for its state.

### Last batch, positions 150–154

| # | Repository | Outcome | Why |
|--:|:--|:--|:--|
| 150 | `tukiains/cloudnetpy` | **reproduced** | the first victim; the other two gave unclean orders after three redraws |
| 151 | `jnoortheen/dynamic-conf` | **reproduced** | all three victims, on the versions its `poetry.lock` pins |
| 152 | `h2non/pook` | collection failed | its pinned pytest, 3.0.7, does not know `--rootdir`, as at #63 and #77 |
| 153 | `MirkoRossini/zanna` | **reproduced** | both victims |
| 154 | `ww-tech/primrose` | source unavailable | the repository is gone, although its organization remains |

These five end the sample: every sampled repository now has a recorded outcome. No new rule was needed, so no note was
added to ADR 0008 before the drafts.

- **Two amd64 retries.** cloudnetpy's matplotlib 3.3.4 has no arm64 wheel for Python 3.6, and pook's `multidict`, which
  aiohttp needs, has none for Python 3.8, so both images were built on the one amd64 retry.
- **What the tests use, again.** The first locks for dynamic-conf, pook and zanna took every package their lock or
  development requirements name, as `poetry install` or tox would. Earlier recipes install only what the code and tests
  import, leaving out linters, documentation tools and coverage reporters, so the locks were redone that way before any
  draft. Two of those first locks could not have been used anyway: one needed a source package that builds only on
  Linux, and one asked for a `typing` release that Python 3.6 refuses.
- **dynamic-conf's** `pytest.ini` names IPython's debugger as `--pdbcls`. pytest loads it only when a debugger opens,
  so IPython is left out, and every run collected and ran without it.
- **The three new incidents are held out**, outside the [locked evaluation set](../../benchmark/locked/README.md), and
  none has been read for its state.

## What the failures say

| Cause | Repositories |
|:--|--:|
| Upstream gone | 9 |
| Runner and recorder limits | 30 |
| Out of scope by design | 4 |
| Reconstructed order | 23 |
| Environment, or the polluter itself | 13 |
| Build tools | 4 |
| Reproduced | 71 |

**Upstream gone (9).** Nothing could change these: the source is lost (#0, #29, #65, #99, #109, #115, #126, #147,
#154).

**Runner and recorder limits (30).** These could change with:

- a writable scratch copy of the source (#1, now built, see below);
- recorder support for Python 3.5 and older (#3, #18, #19, #22, #28, #46, #49, #53, #79, #87, #90, #95, #121, #130);
- dropping `--rootdir` for old pytest (#5, #63, #77, #93, #135, #152). The recorder now adds the option
  ([ADR 0052](../../docs/decisions/0052-pytest-before-rootdir.md)), and these outcomes stay as recorded. Tried again,
  [three of the six confirm](../old-pytest/README.md);
- a longer replay limit for suites whose orders take 15 seconds or more (#32, #33);
- mapping old pytest node IDs (#48, #107). The recorder now uses one form
  ([ADR 0053](../../docs/decisions/0053-one-form-of-node-id.md)), and these outcomes stay as recorded. Tried again,
  [#107 confirms](../old-node-ids/README.md);
- installing the project in the guest, for a package that reads its own installed metadata (#72, #127) or lives only
  under `src/` (#102). Replays can now show the first as installed
  ([ADR 0054](../../docs/decisions/0054-the-projects-own-metadata.md)) and give the second its source roots
  ([ADR 0050](../../docs/decisions/0050-source-roots.md)). These outcomes stay as recorded. Tried again,
  [#72 and #127 confirm](../own-metadata/README.md), and so does [#102](../source-roots/README.md);
- system programs such as `git` in the guest image (#101). A recipe can now lock them
  ([ADR 0055](../../docs/decisions/0055-system-packages-in-guest-images.md)), and this outcome stays as recorded. Tried
  again, [#101 confirms](../system-packages/README.md);
- passing the recorder's options other than on the command line, which a test's own argument parser reads (#103).
  Captured incidents now hide those options ([ADR 0051](../../docs/decisions/0051-command-line-tests-see.md)); screened
  ones, and #103's outcome, stay as recorded.

**Out of scope by design (4).** Nothing could change these: external services need a different evidence contract (#2,
a live API; #89 and #149, data downloaded at import; #96, a polluter that downloads from Google Play).

**Reconstructed order (23).** These could change with choosing unrelated tests that neither fail, skip nor change the
state the victim depends on (#6, #7, #9, #10, #11, #41, #54, #58, #81, #82, #83, #88, #91, #94, #98, #104, #105, #108,
#119, #128, #137, #139, #143). The drafter drops tests that fail or skip from #7 on, but a test that cleans the state
still breaks the order, and at #91, #108 and #137 too many tests skip or fail without the network, at #139 without
tkinter, and at #143 with the cutoff's PyYAML, for three redraws.

**Environment, or the polluter itself (13).** Perhaps dependencies from the project's own time, rather than the
cutoff's, would change these:

- the recorded polluter fails alone (#24, #34, #38 under Python 3, #60, #64, #85 and #110);
- an old pin cannot start with what the cutoff resolves (#31, #40, #148), or with what the project's own lock pins
  beside it (#74);
- a source distribution cannot be built with the cutoff's setuptools (#35).

That was not tried, because the rules fix the environment. At #52 the polluter fails alone because it needs a cache
another test fills.

**Build tools (4).** A compiler in the build image would change these: a dependency is published only as source that
needs one (#42, #57, #66, #131). A recipe can now lock one
([ADR 0055](../../docs/decisions/0055-system-packages-in-guest-images.md)), and these outcomes stay as recorded. Tried
again, all four build, and [#57, #66 and #131 confirm](../system-compilers/README.md).

**Secondary observation, defined after the first batch:** a recorded pair reproduced in isolation (the victim passed
alone and failed right after the polluter) in 5 of the first ten repositories, 8 of the second ten, 6 of the third ten,
5 of the fourth, 5 of the fifth, 7 of the sixth, 5 of the seventh, 6 of the eighth, 6 of the ninth, 5 of the tenth, 5 of
the eleventh, 8 of the twelfth, 7 of the thirteenth, 7 of the fourteenth, 7 of the fifteenth and 3 of the last five.
Twenty-four of those 95 did not survive as incidents: twenty-three because a random reconstructed order brought in tests
that fail, skip or change the state (five in the first two batches, #41, #54, #58, #81, #82, #83, #88, #91, #94, #98,
#104, #105, #108, #119, #128, #137, #139 and #143), and rxpy-backpressure (#32), whose orders run at the confirmation
time limit.
Whether a pair reproduces is not the same question as whether an incident built around it reproduces.

### What state the incidents share

Read from the source of each polluter and victim, **not yet tested by the mechanism check**:

| Incident | Shared state |
|:--|:--|
| `wcraas_common` | environment variables |
| `cornice.ext.swagger` | state inside the library |
| `ljson` | a dict in the tests' data module: the polluter's shallow copy marks a column unique in the shared original |
| `vcdriver` | a module-level config dict, which the polluter fills from `vcdriver_*` environment variables |
| `easypy` | `sys.modules`: the polluter's fixture removes every `easypy` module, so later imports create new classes (the project's CI runs that test file separately) |
| `config-better` | environment variables: `XDG_DATA_HOME`, `XDG_CONFIG_HOME` and `XDG_CACHE_HOME`, one read by each victim |
| `chuda` | the process-wide logging registry: a `--verbose` run configures a named logger |
| `django-hug` | a class-level shared-state dict that keeps a setting after `override_settings` ends |
| `authnzerver` | a database engine cached on the process object (`multiprocessing.current_process().authdb_engine`): the victim's actions keep using the database the polluter opened |
| `pydbvolve` | module functions: `load_config` executes the test configuration into the module's globals, replacing `get_migration_table_schema` and others |
| `epsagon-python` | module functions and an environment variable: reloading `epsagon` with tracing disabled binds `python_wrapper` to a no-op and sets `DISABLE_EPSAGON_PATCH` |
| `terrascan` | a module-level dict of plain data, `jsonOutput`, whose `failures` list is never cleared between runs |
| `coinbase-commerce-python` | a module-level registry of resource classes, `RESOURCE_MAP`, which the polluter clears and refills with its test classes |
| `pyMeterBus` | a boolean class attribute, `meterbus.globals.g.debug` |
| `metcli` | a module function replaced by a `MagicMock` that is never restored |
| `logx` | the formatter of a stream handler that logx keeps per top-level logger name |
| `crom` | a string attribute, `auto_id_type`, on `cromulent.model.factory`, a module-level instance |
| `sqs-polling` | a module global, `_session`, that caches the first boto3 client, here the polluter's mock |
| `anonapi` | factory_boy's sequence counter, which every `PatientNameFactory()` call advances |
| `webssh` | tornado's global `options.maxconn`, set to 1 by the polluter's test class, and a worker the polluter leaves in `webssh.worker.clients` |
| `fissa` | a module global, `fissa.core.datahandler`, rebound to the frame-by-frame handler by low-memory mode |
| `tokendito` | string settings in `tokendito.settings`, such as `okta_username` and `okta_password` |
| `clashogram` | the `LANG` environment variable |
| `myr-base` | Celery's registration of tasks, which by default shares a task defined on one app with every app created later |
| `limitediterables` | the standard library's `time.sleep`, replaced by a `MagicMock` |
| `multiindex` | session-scoped pytest fixtures: one container and the objects in it |
| `knack` | a class attribute of knack's parser, `CLICommandParser.error`, replaced by a test helper |
| `engfmt` | a module global, `Spacer`, rebound to an empty string by `set_preferences` |
| `policyuniverse` | a dict in the test module, `EXPANDED_POLICY_1`, that the code under test changes in place |

When the second batch was published, the mechanism check tested only single environment keys. Module-attribute
handles for plain JSON data followed ([ADR 0011](../../docs/decisions/0011-module-attribute-handles.md)), developed
on `vcdriver`, `ljson` and `django-hug`. For the later batches, by what an adapter can name:

- **Third batch.** `terrascan`'s dict and `pyMeterBus`'s flag are plain data that an attribute handle can name.
  `epsagon-python`'s environment variable fits an environment handle, but the victim fails on the reloaded functions,
  which no adapter restores. Database engines, functions and classes are outside both adapters.
- **Fourth batch.** `crom`'s `factory.auto_id_type` is a plain string an attribute handle can name; the others are a
  mock, a logging handler and a cached client.
- **Fifth batch.** `tokendito`'s settings are plain strings, but the incident's victim checks `okta_password`, a name
  the credential policy refuses to handle; the others are a factory counter, tornado's options object and a rebound
  module.
- **Sixth batch.** `clashogram`'s `LANG` is a single environment variable an environment handle can name; the others
  are Celery's task registry, a replaced standard-library function, pytest fixtures and a replaced method.
- **Seventh batch.** Its five were not read for their state before job policy 4's held-out run, which verified the two
  mechanisms above ([`../job-loop-policy4-heldout/`](../job-loop-policy4-heldout/README.md)); sporco, PyJsonFriendly
  and l293d have not been read.
- **Eighth to thirteenth batches.** These have not been read for their state either, with one exception: Verifone's two
  tests were read during screening, to judge whether they needed the service's credentials. The other 24 are the
  positives of the [locked evaluation set](../../benchmark/locked/README.md).
- **Fourteenth batch.** Its five, screened after the set was locked, have not been read either.

### Secondary analysis after the scratch copy, 2026-12-06

ADR 0009 added the writable scratch copy that position 1 lacked. Re-drafted with `--scratch-copy`, scikit-hep's pair
**confirms**: victim alone pass 3/3, reconstructed order target failure 3/3 at
`tests/dataset/test_numpydataset.py:46`, on linux/amd64. Under the amended runner, the first ten repositories would
give **3 of 10**.

This is a post-hoc analysis. The primary, pre-registered yield stays **2 of 10**, and the ledger keeps position 1's
recorded outcome. From position 10 on, the protocol uses scratch copies (ADR 0008, dated amendment).

### Secondary analysis after source roots, 2026-12-28

ADR 0050 let an incident name the project directories its tests import from, which position 102 (ColonyScanalyser)
lacked. Repeated with `--source-root src` on the same image, 459 tests collect instead of none, and all six recorded
pairs tried **confirm** ([results](../source-roots/README.md)). This too is post hoc: the yield stays **71 of 154**, and
the ledger keeps position 102's recorded outcome.

## Incidents

The reproduced repositories became benchmark incidents, each re-confirmed with the image rebuilt from its published
recipe ([`confirmations/`](confirmations/)):

| Incident | Recipe | Target |
|:--|:--|:--|
| [`wcraas_common-env.json`](../../benchmark/public/wcraas_common-env.json) | [`recipes/wcraas_common`](../../recipes/wcraas_common/) | `AssertionError` at `tests/test_wcraas_common.py:20` |
| [`cornice.ext.swagger-spec.json`](../../benchmark/public/cornice.ext.swagger-spec.json) | [`recipes/cornice.ext.swagger`](../../recipes/cornice.ext.swagger/) | `CorniceSwaggerException` at `cornice_swagger/swagger.py:511` |
| [`scikit-hep-numpydataset.json`](../../benchmark/public/scikit-hep-numpydataset.json) (secondary, scratch copy) | [`recipes/scikit-hep`](../../recipes/scikit-hep/) | `AssertionError` at `tests/dataset/test_numpydataset.py:46` |
| [`ljson-delete.json`](../../benchmark/public/ljson-delete.json) | [`recipes/ljson`](../../recipes/ljson/) | `ValueError` at `ljson/base/disk.py:112` |
| [`vcdriver-config.json`](../../benchmark/public/vcdriver-config.json) | [`recipes/vcdriver`](../../recipes/vcdriver/) | `AssertionError` at `test/unit/test_config.py:100` |
| [`easypy-multiexception.json`](../../benchmark/public/easypy-multiexception.json) | [`recipes/easypy`](../../recipes/easypy/) | `_queue.Empty` at `tests/test_concurrency.py:170` |
| [`config-better-xdg-cache.json`](../../benchmark/public/config-better-xdg-cache.json) | [`recipes/config-better`](../../recipes/config-better/) | `AssertionError` at `tests/test___init__.py:124` |
| [`chuda-verbose.json`](../../benchmark/public/chuda-verbose.json) | [`recipes/chuda`](../../recipes/chuda/) | `AssertionError` at `tests/test_app.py:35` |
| [`django-hug-camelcase.json`](../../benchmark/public/django-hug-camelcase.json) | [`recipes/django-hug`](../../recipes/django-hug/) | `AssertionError` at `tests/test_api.py:56` |
| [`authnzerver-create-user.json`](../../benchmark/public/authnzerver-create-user.json) | [`recipes/authnzerver`](../../recipes/authnzerver/) | `AssertionError` at `authnzerver/tests/test_auth_creation.py:137` |
| [`pydbvolve-load-config.json`](../../benchmark/public/pydbvolve-load-config.json) | [`recipes/pydbvolve`](../../recipes/pydbvolve/) | `AssertionError` at `tests/unittests/test_00_initialization.py:107` |
| [`epsagon-python-disable.json`](../../benchmark/public/epsagon-python-disable.json) | [`recipes/epsagon-python`](../../recipes/epsagon-python/) | `TypeError` at `tests/wrappers/test_python_function.py:32` |
| [`terrascan-failures.json`](../../benchmark/public/terrascan-failures.json) | [`recipes/terrascan`](../../recipes/terrascan/) | `AssertionError` at `tests/test_terrascan.py:26` |
| [`coinbase-commerce-python-resource-map.json`](../../benchmark/public/coinbase-commerce-python-resource-map.json) | [`recipes/coinbase-commerce-python`](../../recipes/coinbase-commerce-python/) | `AssertionError` at `tests/api_resources/base/test_create_api_resource.py:19` |
| [`pyMeterBus-debug.json`](../../benchmark/public/pyMeterBus-debug.json) | [`recipes/pyMeterBus`](../../recipes/pyMeterBus/) | `AssertionError` at `tests/test_globals.py:19` |
| [`metcli-met-request.json`](../../benchmark/public/metcli-met-request.json) | [`recipes/metcli`](../../recipes/metcli/) | pytest's `Failed` at `metcli/test_metcli.py:28` |
| [`logx-plain-output.json`](../../benchmark/public/logx-plain-output.json) | [`recipes/logx`](../../recipes/logx/) | `AssertionError` at `tests/test_logx.py:29` |
| [`crom-auto-id.json`](../../benchmark/public/crom-auto-id.json) | [`recipes/crom`](../../recipes/crom/) | `ConfigurationError` at `cromulent/model.py:281` |
| [`sqs-polling-session.json`](../../benchmark/public/sqs-polling-session.json) | [`recipes/sqs-polling`](../../recipes/sqs-polling/) | `AssertionError` at `sqs_polling/tests/test_sqs_polling.py:83` |
| [`anonapi-factory-sequence.json`](../../benchmark/public/anonapi-factory-sequence.json) | [`recipes/anonapi`](../../recipes/anonapi/) | `AssertionError` at `tests/test_cli_create.py:197` |
| [`webssh-maxconn.json`](../../benchmark/public/webssh-maxconn.json) | [`recipes/webssh`](../../recipes/webssh/) | `AssertionError` at `tests/test_app.py:55` |
| [`fissa-lowmemory.json`](../../benchmark/public/fissa-lowmemory.json) | [`recipes/fissa`](../../recipes/fissa/) | `AttributeError` at `fissa/core.py:325` |
| [`tokendito-settings.json`](../../benchmark/public/tokendito-settings.json) | [`recipes/tokendito`](../../recipes/tokendito/) | `AssertionError` at `tests/unit_test.py:103` |
| [`clashogram-lang.json`](../../benchmark/public/clashogram-lang.json) | [`recipes/clashogram`](../../recipes/clashogram/) | `AssertionError` at `test_everything.py:221` |
| [`myr-base-shared-task.json`](../../benchmark/public/myr-base-shared-task.json) | [`recipes/myr-base`](../../recipes/myr-base/) | `AssertionError` at `tests/test_base.py:26` |
| [`limitediterables-sleep.json`](../../benchmark/public/limitediterables-sleep.json) | [`recipes/limitediterables`](../../recipes/limitediterables/) | `AssertionError` at `tests/test_iterables.py:69` |
| [`multiindex-session-fixture.json`](../../benchmark/public/multiindex-session-fixture.json) | [`recipes/multiindex`](../../recipes/multiindex/) | `AssertionError` at `multiindex/tests/test_multiindex.py:39` |
| [`knack-parser-error.json`](../../benchmark/public/knack-parser-error.json) | [`recipes/knack`](../../recipes/knack/) | `AssertionError` at `tests/test_cli_scenarios.py:75` |
| [`engfmt-constants.json`](../../benchmark/public/engfmt-constants.json) | [`recipes/engfmt`](../../recipes/engfmt/) | `AssertionError` at `test_constants.py:5` |
| [`sporco-plot.json`](../../benchmark/public/sporco-plot.json) | [`recipes/sporco`](../../recipes/sporco/) | `TypeError` at `tests/test_plot.py:95` |
| [`PyJsonFriendly-test-01.json`](../../benchmark/public/PyJsonFriendly-test-01.json) | [`recipes/PyJsonFriendly`](../../recipes/PyJsonFriendly/) | `AssertionError` at `tests/test_pyJsonFriendly.py:66` |
| [`l293d-force-selection.json`](../../benchmark/public/l293d-force-selection.json) | [`recipes/l293d`](../../recipes/l293d/) | `AssertionError` at `tests/test_l293d.py:35` |
| [`policyuniverse-expand.json`](../../benchmark/public/policyuniverse-expand.json) | [`recipes/policyuniverse`](../../recipes/policyuniverse/) | `AssertionError` at `policyuniverse/tests/test_expander_minimizer.py:153` |
| [`impedance.py-each-element.json`](../../benchmark/public/impedance.py-each-element.json) | [`recipes/impedance.py`](../../recipes/impedance.py/) | `AttributeError` at `impedance/tests/test_circuit_elements.py:45` |
| [`jupyter-sigplot-empty-object.json`](../../benchmark/public/jupyter-sigplot-empty-object.json) | [`recipes/jupyter-sigplot`](../../recipes/jupyter-sigplot/) | `AssertionError` at `test/test_jupyter_sigplot.py:24` |
| [`compilertools-init.json`](../../benchmark/public/compilertools-init.json) | [`recipes/compilertools`](../../recipes/compilertools/) | `Failed` at `tests/test___init__.py:18` |
| [`python-httpproblem-response.json`](../../benchmark/public/python-httpproblem-response.json) | [`recipes/python-httpproblem`](../../recipes/python-httpproblem/) | `JSONDecodeError` at `tests/test_problem.py:131` |
| [`Verifone-defaults.json`](../../benchmark/public/Verifone-defaults.json) | [`recipes/Verifone`](../../recipes/Verifone/) | `AssertionError` at `tests/test_verifone.py:40` |
| [`pythondi-configure.json`](../../benchmark/public/pythondi-configure.json) | [`recipes/pythondi`](../../recipes/pythondi/) | `InjectException` at `pythondi/__init__.py:76` |
| [`PySyncDroid-do-sync.json`](../../benchmark/public/PySyncDroid-do-sync.json) | [`recipes/PySyncDroid`](../../recipes/PySyncDroid/) | `AssertionError` at `tests/test_sync.py:518` |
| [`devtracker-add-start.json`](../../benchmark/public/devtracker-add-start.json) | [`recipes/devtracker`](../../recipes/devtracker/) | `FileNotFoundError` at `devtracker/time.py:20` |
| [`colltools-no-instances.json`](../../benchmark/public/colltools-no-instances.json) | [`recipes/colltools`](../../recipes/colltools/) | `AssertionError` at `tests/test_name_registry.py:11` |
| [`py_ev-reset.json`](../../benchmark/public/py_ev-reset.json) | [`recipes/py_ev`](../../recipes/py_ev/) | `AssertionError` at `tests/test_py_ev.py:9` |
| [`py-vkontakte-message.json`](../../benchmark/public/py-vkontakte-message.json) | [`recipes/py-vkontakte`](../../recipes/py-vkontakte/) | `AssertionError` at `tests/test_message.py:26` |
| [`plai-undeclared.json`](../../benchmark/public/plai-undeclared.json) | [`recipes/plai`](../../recipes/plai/) | pytest's `Failed` at `tests/test_evaluation.py:53` |
| [`jackfruit-single-view.json`](../../benchmark/public/jackfruit-single-view.json) | [`recipes/jackfruit`](../../recipes/jackfruit/) | `AssertionError` at `tests/test_jackfruit.py:40` |
| [`base10-fields-exception.json`](../../benchmark/public/base10-fields-exception.json) | [`recipes/base10`](../../recipes/base10/) | `NameError` at `base10/base.py:36` |
| [`qgrid-multi-index.json`](../../benchmark/public/qgrid-multi-index.json) | [`recipes/qgrid`](../../recipes/qgrid/) | `AssertionError` at `qgrid/tests/test_grid.py:105` |
| [`docker-pretty-ps-display-name.json`](../../benchmark/public/docker-pretty-ps-display-name.json) | [`recipes/docker-pretty-ps`](../../recipes/docker-pretty-ps/) | `KeyError` at `dockerprettyps/__init__.py:583` |
| [`filestack-python-upload-part.json`](../../benchmark/public/filestack-python-upload-part.json) | [`recipes/filestack-python`](../../recipes/filestack-python/) | `Exception` at `filestack/uploads/intelligent_ingestion.py:39` |
| [`nodal-noop-name.json`](../../benchmark/public/nodal-noop-name.json) | [`recipes/nodal`](../../recipes/nodal/) | `AssertionError` at `tests/nodal/nodes/test_noop.py:33` |
| [`Tale-unsubscribe-all.json`](../../benchmark/public/Tale-unsubscribe-all.json) | [`recipes/Tale`](../../recipes/Tale/) | `AssertionError` at `tests/test_pubsub.py:152` |
| [`QTAF-assert-failure.json`](../../benchmark/public/QTAF-assert-failure.json) | [`recipes/QTAF`](../../recipes/QTAF/) | `AssertionError` at `tests/test_testbase/test_assert.py:76` |
| [`flask-smorest-max-page-size.json`](../../benchmark/public/flask-smorest-max-page-size.json) | [`recipes/flask-smorest`](../../recipes/flask-smorest/) | `AssertionError` at `tests/test_pagination.py:309` |
| [`plcx-clientx.json`](../../benchmark/public/plcx-clientx.json) | [`recipes/plcx`](../../recipes/plcx/) | `TimeoutError` at `plcx/comm/client.py:64` |
| [`HARK-simulated-values.json`](../../benchmark/public/HARK-simulated-values.json) | [`recipes/HARK`](../../recipes/HARK/) | `AssertionError` at `HARK/ConsumptionSaving/tests/test_IndShockConsumerType.py:105` |
| [`schematics_to_swagger-compound-type.json`](../../benchmark/public/schematics_to_swagger-compound-type.json) | [`recipes/schematics_to_swagger`](../../recipes/schematics_to_swagger/) | `AssertionError` at `tests/test_model.py:121` |
| [`wellpathpy-wellhead.json`](../../benchmark/public/wellpathpy-wellhead.json) | [`recipes/wellpathpy`](../../recipes/wellpathpy/) | `AssertionError` at `wellpathpy/test/test_location.py:44` |
| [`elemental-send-request.json`](../../benchmark/public/elemental-send-request.json) | [`recipes/elemental`](../../recipes/elemental/) | `AssertionError` at `elemental/client_test.py:74` |
| [`pytidy-dataclass-insertion.json`](../../benchmark/public/pytidy-dataclass-insertion.json) | [`recipes/pytidy`](../../recipes/pytidy/) | `RetrievingError` at `pytidy/registry.py:42` |
| [`mdutils-create-md-file.json`](../../benchmark/public/mdutils-create-md-file.json) | [`recipes/mdutils`](../../recipes/mdutils/) | `FileNotFoundError` at `mdutils/fileutils/fileutils.py:23` |
| [`pytm-defaults.json`](../../benchmark/public/pytm-defaults.json) | [`recipes/pytm`](../../recipes/pytm/) | `AttributeError` at `pytm/pytm.py:957` |
| [`OccamTools-progress-bars.json`](../../benchmark/public/OccamTools-progress-bars.json) | [`recipes/OccamTools`](../../recipes/OccamTools/) | `AssertionError` at `test/test_occam_data.py:211` |
| [`Flask-JWT-Router-jwt-route.json`](../../benchmark/public/Flask-JWT-Router-jwt-route.json) | [`recipes/Flask-JWT-Router`](../../recipes/Flask-JWT-Router/) | `AssertionError` at `tests/test_routing.py:89` |
| [`freezegun-import-after-start.json`](../../benchmark/public/freezegun-import-after-start.json) | [`recipes/freezegun`](../../recipes/freezegun/) | `AssertionError` at `tests/test_class_import.py:140` |
| [`saga-excel-merge.json`](../../benchmark/public/saga-excel-merge.json) | [`recipes/saga`](../../recipes/saga/) | `FileNotFoundError` at `saga/file_types/excel_file.py:97` |
| [`ReactOBus-db-run.json`](../../benchmark/public/ReactOBus-db-run.json) | [`recipes/ReactOBus`](../../recipes/ReactOBus/) | `AttributeError` at `tests/test_db.py:57` |
| [`pyradigm-save-load.json`](../../benchmark/public/pyradigm-save-load.json) | [`recipes/pyradigm`](../../recipes/pyradigm/) | `ConstantValuesException` at `pyradigm/base.py:1380` |
| [`observed-callbacks.json`](../../benchmark/public/observed-callbacks.json) | [`recipes/observed`](../../recipes/observed/) | `AssertionError` at `observed_test.py:270` |
| [`cloudnetpy-find-rain.json`](../../benchmark/public/cloudnetpy-find-rain.json) | [`recipes/cloudnetpy`](../../recipes/cloudnetpy/) | `AssertionError` at `tests/unit/test_classify.py:43` |
| [`dynamic-conf-config-writing.json`](../../benchmark/public/dynamic-conf-config-writing.json) | [`recipes/dynamic-conf`](../../recipes/dynamic-conf/) | `NotImplementedError` at `dynamic_conf/_conf.py:80` |
| [`zanna-class-decorated.json`](../../benchmark/public/zanna-class-decorated.json) | [`recipes/zanna`](../../recipes/zanna/) | `TypeError` at `zanna/_default_binder.py:99` |

Each reproduced repository contributes one incident, its first confirmed pair, so a repository with several victims
does not count several times. The ledger records every pair's outcome.

**Which incidents are still held out.**

- The first nine were held out from ranked search, then informed its revision, so they are now development cases
  ([ADR 0007](../../docs/decisions/0007-ranked-polluter-search.md), amendment).
- The third batch's six were the held-out set for revised ranked search and for attribute handles
  ([`../search-heldout/`](../search-heldout/), [`../attribute-handles/`](../attribute-handles/)); nothing was changed
  after seeing them; the fourth to sixth batches followed the same way. All nineteen of the third to sixth batches
  were then the held-out set for job policy 3 ([`../job-loop-heldout/`](../job-loop-heldout/README.md)), so they are
  now development cases too.
- The seventh batch's five were the held-out set for job policy 4
  ([`../job-loop-policy4-heldout/`](../job-loop-policy4-heldout/README.md)) and are development cases now.
- The eighth batch's six, the ninth, tenth and eleventh batches' two each, the twelfth batch's seven and the
  thirteenth batch's six have informed nothing but screening: together, 25 incidents from 25 repositories. Verifone's
  two tests were read during screening (above). The other 24 are the positives of the
  [locked evaluation set](../../benchmark/locked/README.md), so no policy runs on them before a declaration is pushed.
- The fourteenth batch's five (elemental to OccamTools), the fifteenth batch's six (Flask-JWT-Router to observed) and
  the last batch's three (cloudnetpy, dynamic-conf and zanna) were screened after the set was locked. They are held
  out too, outside the set.

**Two re-confirmations needed a retry.** On the images rebuilt from the published recipes, the first attempt for
`vcdriver-config` and `django-hug-camelcase` each had trials that hit the 15-second replay limit (15 to 19 seconds,
right after six image builds). Those trials are invalid evidence, not a different outcome. One clean retry confirmed
both, with every run between 2 and 6 seconds. The timed-out attempts are published in
[`confirmations/timed-out/`](confirmations/timed-out/).

## Limits

- **154 repositories is a rough estimate.** 71 of 154 is consistent with a wide range of true rates.
  The sample is used up; a larger one needs a new pre-registered draw.
- **Rules, not tuning.** Environments follow fixed rules. A repository might reproduce under a hand-tuned environment
  or another seed, and the records say exactly what was tried.
- **Builds ran on arm64,** with twenty amd64 builds under emulation (#1, #13, #23, #27, #34, #41, #45, #48, #52, #70,
  #72, #89, #93, #106, #107, #111, #113, #141, #150, #152).
- **Image IDs** in the ledger are those of the original screening builds. The published locks had local path
  comments rewritten to `requirements.in`, which changes no requirement but does change an image's ID, so the
  reproduced repositories' images were rebuilt from their recipes and re-confirmed. The third batch's locks lost
  uv's header instead, a comment naming the local interpreter path, with the same effect; all six re-confirmed on
  the first attempt. The fourth to fourteenth batches' locks were compiled without the header, and their incidents also
  re-confirmed on the first attempt.
- **Contamination:** these are public historical pairs, graded HIGH.

## Files

- [`sample.json`](sample.json): the pre-registered order, with the filter, counts, seed, exclusions and the
  CC BY 4.0 attribution and modification notice for the iPFlakies data (Wang, Chen and Lam,
  [doi:10.5281/zenodo.6176417](https://doi.org/10.5281/zenodo.6176417)).
- [`records.jsonl`](records.jsonl): one record per screened repository, in sample order.
- [`attempts/`](attempts/): `requirements.in` and the hash-locked `requirements.txt` for every repository that
  reached a build.
- [`confirmations/`](confirmations/): `ow confirm` reports for the benchmark incidents, on images rebuilt from the
  published recipes; [`timed-out/`](confirmations/timed-out/) keeps the two first attempts that hit the replay limit.

```bash
uv run ow-curate summary --sample results/screening/sample.json --ledger results/screening/records.jsonl
```
