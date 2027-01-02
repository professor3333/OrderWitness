# Changelog

All notable changes to OrderWitness are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). A 0.x version says the interface can still change: the
blueprint's release gates, which v1.0.0 must pass, are not met yet
([ADR 0018](docs/decisions/0018-versions-and-releases.md)). 0.1.0 and 0.2.0 were published as pre-releases.

Results are measured on development or held-out incidents as each linked page says; none is a claim about other
projects.

## [Unreleased]

### Results

- A twenty-second published hosted run reproduced all 18 bundles with `ow 0.16.0` at the commit tagged `v0.16.0`
  ([record](results/reproduction/2027-01-02-github-hosted.json),
  [doctor](results/reproduction/doctor/2027-01-02-github-hosted.json)).

## [0.16.0] - 2027-01-02

### Added

- `ow vm-run` gives a command a disposable virtual machine as its container engine, and deletes it afterwards
  ([ADR 0056](docs/decisions/0056-a-disposable-vm-for-each-run.md), [guide](docs/operations/disposable-vm.md)). The
  engine inside is rootless, and the VM is sealed from every network and from `sudo` before project code runs.
  `ow vm-build` builds the pinned base it clones, with Lima. Both are optional: every command still runs on the engine
  you have.

### Results

- Inside the disposable VM, 16 of the 18 published claims gave the published verdict, with the same outcomes in every arm.
  The other two need an amd64 machine. All 90 container and security tests passed in it on hosted Linux
  ([results](results/disposable-vm/README.md)).
- The 18 published claims are declared and packed for a verifier under its own account
  ([plan](results/separate-verifier/DECLARED.md)). They have not run, and will not in this project (see Changed). The
  account guide now says to copy the images, because a candidate names its image by ID and rebuilding one changes it.
- Four screened projects that had no image, because a dependency needs a compiler, all build with a locked one, and three
  confirm: sdklib, pydeploy and lib-cove ([results](results/system-compilers/README.md)). lib-cove's shared default
  configuration is a signed mechanism, the 14th repository with one. This is a secondary analysis: the yield stays 71 of
  154.
- A twenty-first published hosted run reproduced all 18 bundles with `ow 0.15.0` at the commit tagged `v0.15.0`
  ([record](results/reproduction/2026-12-29-github-hosted-2.json),
  [doctor](results/reproduction/doctor/2026-12-29-github-hosted-2.json)).

### Changed

- The verifier will not get an operating-system account of its own in this project. What separates it from the
  controller, and what that does not stop, is recorded
  ([ADR 0057](docs/decisions/0057-the-verifier-shares-the-developers-account.md)). The guide and the separation check
  stay for anyone who wants one.

### Fixed

- An image built for a processor the engine cannot run stops a replay with exit status 3, and the verifier signs nothing.
  Before, each trial counted as invalid, and the verifier signed *inconclusive* without naming the reason.

## [0.15.0] - 2026-12-29

### Added

- Projects that look up their own installed version can be replayed
  ([ADR 0054](docs/decisions/0054-the-projects-own-metadata.md)). The recorder names the project's own installed
  packages, the incident keeps them, and every replay shows them as installed, by name and version only.
  `ow collect`, `ow-curate draft` and `ow-curate control` take `--installed NAME==VERSION`.
- A guest image can hold system programs such as `git`
  ([ADR 0055](docs/decisions/0055-system-packages-in-guest-images.md)). `ow-curate system-lock` locks Debian packages by
  archive and SHA-256, and the build installs exactly those files under the Python environment. Existing recipes build
  as before.

### Results

- Two screened projects that look up their own installed version, h5nav and instabrade, both confirm when tried again
  ([results](results/own-metadata/README.md)). This is a secondary analysis: the yield stays 71 of 154.
- dzonegit, whose tests run `git`, confirms when tried again on an image that has it
  ([results](results/system-packages/README.md)), also as a secondary analysis. It is the 88th recipe, and the first with
  a system lock.
- A twentieth published hosted run reproduced all 18 bundles with `ow 0.14.0` at the commit tagged `v0.14.0`
  ([record](results/reproduction/2026-12-29-github-hosted.json),
  [doctor](results/reproduction/doctor/2026-12-29-github-hosted.json)).

## [0.14.0] - 2026-12-29

### Added

- A recipe for ColonyScanalyser, whose package lives only under `src/`, and two evidence bundles from it: a counter on a
  class, signed as mechanism supported, and a near-miss control declared beforehand, signed as order witness only. 18
  bundles are published, and `make reproduce` now replays a `src/` project
  ([verdicts](results/signed/README.md)).
- Projects with a pytest older than 3.5 can run: the recorder adds the `--rootdir` option that such a version lacks. CI
  now tests the recorder with pytest 3.0.3 too ([ADR 0052](docs/decisions/0052-pytest-before-rootdir.md)).

### Changed

- An incident captured by an earlier release, under a pytest older than 4.0 and with tests in plain classes, has to be
  captured again: it holds the older test names, so its replays now stop before any test runs
  ([ADR 0053](docs/decisions/0053-one-form-of-node-id.md)).
- The guide to recording a CI run fetches the 0.14.0 recorder.

### Fixed

- Under pytest before 4.0, tests in plain classes are named `Class::method`, as every later pytest names them, not
  `Class::()::method` ([ADR 0053](docs/decisions/0053-one-form-of-node-id.md)).
- Under pytest before 3.9, a run the recorder refuses ends with status 4, as documented, not with an internal error.
- The evaluation page's count of signed verdicts left out the case study's and the `src/` project's first claim.

### Results

- Three projects whose tests an old pytest names `Class::()::method`, tried again: pyswarms confirms for all three
  victims, and on the other two the pairs reproduce but longer orders pass. The yield stays 71 of 154
  ([results](results/old-node-ids/README.md)).
- Six projects that screening could not collect because of an old pytest, tried again: three confirm, and the verifier
  signed a mechanism on one, debinterface. This is a secondary analysis, and the yield stays 71 of 154
  ([results](results/old-pytest/README.md)).
- A nineteenth published hosted run reproduced all 18 bundles, ColonyScanalyser's two included
  ([record](results/reproduction/2026-12-28-github-hosted-2.json), [doctor](results/reproduction/doctor/2026-12-28-github-hosted-2.json)).
- An eighteenth published hosted run reproduced all 16 bundles with `ow 0.13.0` at the commit tagged `v0.13.0`, and its
  `ow doctor` checks found nothing failed ([record](results/reproduction/2026-12-28-github-hosted.json),
  [doctor](results/reproduction/doctor/2026-12-28-github-hosted.json)).
- ColonyScanalyser, whose package lives under `src/` and which could not collect a test in screening, collects 459 with
  source roots. All six recorded pairs tried confirm, and a job's claim on a class attribute is signed as mechanism
  supported. A secondary result: the screening yield stays 71 of 154 ([results](results/source-roots/README.md)).

## [0.13.0] - 2026-12-28

### Added

- Projects whose package lives under `src/` can be replayed ([ADR 0050](docs/decisions/0050-source-roots.md)). The guest
  never installs a project, so nothing outside the checkout's root could be imported. The recorder now names the project
  directories its interpreter started with, from an editable install or `PYTHONPATH`; the captured incident keeps them,
  and every replay puts them on the import path. `ow collect`, `ow-curate draft` and `ow-curate control` take
  `--source-root`. Incidents without source roots keep their digests.

### Changed

- The guide to recording a CI run fetches the 0.13.0 recorder, which both changes here need. It fetched 0.5.0's.

### Fixed

- Adding the recorder to a CI job could fail a test that reads `sys.argv`, for example through `argparse`, because the
  test saw the recorder's options as its own. The recorder now removes them before the project's code loads, and replays
  of a captured incident show tests a bare command line. Incidents made earlier replay as before
  ([ADR 0051](docs/decisions/0051-command-line-tests-see.md)).
- In the container tests, `ow-curate draft` and `control` still ran each replay under the product's 15 s limit, not
  the tests' 60 s, because each sets its runner's limit from its own `--timeout`. A busy hosted runner timed one out.
  The tests now give that option the test limit too, and a test checks every command's `--timeout` there.

### Results

- A seventeenth published hosted run reproduced all 16 bundles with `ow 0.12.0` at the commit tagged `v0.12.0`, and
  its `ow doctor` checks found nothing failed
  ([record](results/reproduction/2026-12-26-github-hosted.json),
  [doctor](results/reproduction/doctor/2026-12-26-github-hosted.json)).

## [0.12.0] - 2026-12-26

### Added

- `docs/README.md`, which GitHub shows when one opens the folder, says what each document is for: the pages that
  explain the project, the case studies, the command reference and the guides, the design decisions and how the
  figures are drawn. The README's documentation table links it, and a test fails while a document is missing from it.
- Guides at the top of `recipes/`, `tests/` and `benchmark/`. The first says what a recipe holds and how its image is
  built, with the recipes counted by guest Python, kept to the recipes by a test; the second gives the test suites,
  what they run on and their markers; the third, the two sets of incidents.
- Guides at the top of `images/` and `site/`: the Containerfile every guest image is built from and who builds from it,
  the upstream seccomp profile and how the guests' own is derived from it; the evidence explorer's page files, how to
  build and preview the site, and what its build checks.

### Changed

- `ow --help` and `ow-verifier --help` list their commands in the command reference's order, from investigating an
  incident to checking a machine, instead of the order they were added in; `ow --help` ends with a link to the
  reference for its own version. A test keeps each program's order in step with the page.
- The architecture page groups its components in the order an incident meets them, from a red CI run to a job, then
  replays, the polluter search, the job, verifying and publishing, and operating, each with a paragraph of its own and
  the longest split into points. The table before held 26 rows, one cell of them over 2,700 characters long.
- The threat model gives the GitHub integration a section of its own, in three parts, deliveries; streams, archives
  and jobs; and checks, with each threat's control in a sentence and its tests one per line. They were 16 rows of a
  23-row table whose cells ran to 770 characters. What keeps traces local now sits with the other secrets.
- The App guide's opening, its worker, its check publication and its record of real runs are points instead of
  paragraphs of up to eleven lines, and the evaluation page's notes on its table of job runs are a list, set apart
  from what the table shows, instead of one block of small print.

### Fixed

- The architecture page said attribute mechanisms were signed on four repositories. The signed verdicts support one
  on seven: the three job policy 4 found, chuda's in its development run and engfmt's and policyuniverse's in its
  held-out run, were missing.
- The held-out search page's reading still gave the tally over twenty-eight incidents, eight wins and nineteen ties,
  from before the seventh batch. Over the thirty-three it ran on, as its own summary and the test that pins the
  records say, ranked search won eight times, tied twenty-four times and lost once.
- The architecture page's layout left out five packages, `intake`, `publish`, `telemetry`, `inventory` and
  `evaluation`, seven modules, among them `doctor.py` and `explorer.py`, and the `site` and `.github` folders. It now
  names each package, module and folder, and a test keeps it to what git tracks.
- A note under the evaluation page's table of job runs said the plain search check made no claim the verifier had not
  judged, but a sentence added between them made it read as no mechanism claim at all. Each arm of that check claimed
  11 supported mechanisms; it asked for no verdict, because an earlier signed one covers each claim.

### Results

- A sixteenth published hosted run reproduced all 16 bundles with `ow 0.11.0` at the commit tagged `v0.11.0`, and its
  `ow doctor` checks found nothing failed
  ([record](results/reproduction/2026-12-25-github-hosted.json),
  [doctor](results/reproduction/doctor/2026-12-25-github-hosted.json)).

## [0.11.0] - 2026-12-25

### Added

- The evidence explorer's overview shows the figure of the five arms, drawn for the light or the dark theme, with
  links to the signed verdicts and the source. The site build copies the figure from `docs/assets`, and a test keeps
  the two the same.
- The explorer's screening page can be filtered by outcome, and searched by repository or by the words of a reason,
  like the verdict and job pages.
- An index of the published results, `results/README.md`, groups the 37 folders by the question each answers, with a
  line on what each holds, so the README's link to the results no longer opens a bare list of folder names. A test
  keeps every folder in the index.
- The screening page opens with a figure of where the 154 screened repositories went, one square per repository in
  the pre-registered order, coloured by its outcome in the screening ledger, for the light or the dark theme.
  `docs/assets/render_figures.py` draws it from the ledger, and a test keeps the two the same.

### Changed

- The evidence explorer's verdict and job tables show each row's run under its repository or incident instead of in
  a column of its own, so a row takes fewer lines. A handle breaks only after a dot, a colon or an underscore, never
  inside a name, and the reproductions list the newest run first.
- The README's "How it works" shows a drawn figure of the five steps of a job, for the light or the dark theme, in
  place of a Mermaid chart that GitHub shrank to the page's width, with its labels too small to read and its zoom
  buttons over the two outcomes. `docs/assets/render_figures.py` draws it with the other figures.
- The architecture page shows a drawn figure of the controller, the guest and the verifier, and what crosses between
  them, in place of a Mermaid chart that GitHub shrank the same way.
- The evaluation page opens its acceptance gates with a short table of each gate's status, and gives each gate its own
  section: what was asked for, what was measured, point by point, and the status. The four-column table before it
  left each column a few words wide on GitHub.
- The status page lists the parts of milestone 6, and of the code index, one per line, in place of two paragraphs, one
  of them twenty lines long.
- The status page gives each milestone a short section of its own, with its goal and what it has so far point by
  point, each design decision linked, in place of a four-column table whose last cell for milestone 6 held ten items.
- The command reference gives each command a section of its own: what it does, its options one per line, and its exit
  status on one line, in place of four-column tables whose descriptions ran to five lines in a cell. The contents link
  every command by group, and a test keeps the reference to the subcommands the three programs accept.
- The screening page gives each cause of failure its own short paragraph, with what could change it listed point by
  point, beside a table of the counts. One cell of the table before held fourteen remedies in a row. What the later
  batches' state means for the two adapters, and which incidents are still held out, are lists by batch.
- A `ci` run on main is no longer cancelled when the next merge lands: each commit on main has a concurrency group of
  its own. A commit that had passed on its branch and its pull request showed a cancelled check, as a red cross, on
  every page where it was the latest change.

### Fixed

- The evidence explorer listed a day's first clean-machine run after that day's later ones, because it sorted the
  record names. Records are now ordered by date, then by the day's number, and a record whose name carries no date
  stops the build.
- The figure scripts in `docs/assets` are type-checked with the rest of the code. They were outside mypy's files, and
  the figure script held three assignments of a fraction to a name first bound to a whole number.
- The status page still said mechanisms were signed on eight repositories, six of them from the pre-registered sample.
  The signed verdicts support a mechanism on 11, nine of them from the sample, as the README says.

### Results

- A fifteenth published hosted run reproduced all 16 bundles with `ow 0.10.0` at the commit tagged `v0.10.0`, and its
  `ow doctor` checks found nothing failed
  ([record](results/reproduction/2026-12-24-github-hosted.json),
  [doctor](results/reproduction/doctor/2026-12-24-github-hosted.json)).

## [0.10.0] - 2026-12-24

### Added

- An end-to-end suite runs every terminal outcome in containers on our own fixture projects. A recorded red run goes
  through capture, a job with no model call, the verifier, a check, an exported bundle and its replay, to a signed
  `mechanism_supported`. A claim whose transfer fails is signed `order_witness_only` and replays. A failed prediction
  changes the next probe. Two incidents that do not reproduce close `inconclusive`, and a parallel run gives no
  incident ([#205](https://github.com/professor3333/OrderWitness/issues/205)).
- `ow compare` compares two arms on the same incidents from a table of outcomes, by an analysis fixed before the
  locked run ([ADR 0049](docs/decisions/0049-paired-analysis.md)). Seeds are averaged within an incident. The interval
  is a seeded percentile bootstrap over repositories, and the decision comes from that interval and a declared margin.
  False claims on controls come with a Clopper-Pearson bound, and cost per supported mechanism is undefined when none
  is supported. A positive without both arms is refused, never left out.
- The README opens with a terminal recording of a real run on parse_it: the job names the polluter and the key with no
  model, the verifier signs `mechanism_supported`, and the bundle replays offline. Waits are shortened, with their real
  times printed. The recording (`docs/assets/demo-parse-it.cast.json`) is rendered by `docs/assets/render_demo.py`,
  and a test keeps the SVG equal to that rendering.
- Two README figures, each drawn for the light and the dark theme: the five arms of a mechanism check, and the
  headline numbers as tiles. `docs/assets/render_figures.py` draws the numbers from the committed records (the
  screening ledger, the signed verdicts, the latest hosted reproduction and the boundary probes), and a test keeps
  the pictures equal to the records and each number in the README's results table.
- A [command reference](docs/commands.md), grouped by task, with the commands the README's table never listed, and an
  [index of the design decisions](docs/decisions/README.md) by area, which a test keeps complete.

### Changed

- The README reads as a project page: the demo, why OrderWitness, the experiment, the results with their figure, a
  quick start, and a short status table and documentation map. The long tables moved to their own pages, and the
  item-by-item status to [docs/status.md](docs/status.md).
- The docs test also checks links in HTML tags (`href`, `src`, `srcset`), so a missing picture fails it.

### Results

- A fourteenth published hosted run reproduced all 16 bundles with `ow 0.9.0` at the commit tagged `v0.9.0`, and its
  `ow doctor` checks found nothing failed, with the canary passing in the Python 3.6 and 3.8 images
  ([record](results/reproduction/2026-12-23-github-hosted-3.json),
  [doctor](results/reproduction/doctor/2026-12-23-github-hosted-3.json)).
- The paired analysis, tried on two published development runs with a trial margin and seed: fixed and plain agree on
  all 37 incidents, so the interval is the point 0. The 1.5B's interval lies below 0. The 7B made the fixed policy's
  three claims, but its replays took a median 24.2 s longer per incident, the memory problem of #127
  ([results](results/paired-analysis/README.md)).

## [0.9.0] - 2026-12-23

### Added

- Every recipe image has an inventory: `ow-curate inventory` reads the image from inside, under the replay boundary,
  and writes a CycloneDX list of its Python distributions and Debian packages beside the recipe. A test keeps each
  tied to its recipe's base, lock and Containerfile. `ow-curate scan` asks OSV about every inventoried package and
  writes a dated report ([ADR 0045](docs/decisions/0045-guest-image-inventory-and-scan.md)).
- `ContainerRunner.run_script` runs a standard-library script in an image, in the replay boundary, and returns the
  one file it may write.
- `ow report` reports on a job ledger's last hours without changing it: the runs and leases as they stand, then
  intake, runs, attempts and their charge, replays per image and decisions per pinned model, from the receipts without
  their output. It ends with what needs attention, such as a lease that ended with attempts in flight, a receipt that is
  missing or changed, or a rise in failing replays, and exits 1 if anything does
  ([ADR 0047](docs/decisions/0047-operating-report.md), [guide](docs/operations/daily-report.md),
  [#198](https://github.com/professor3333/OrderWitness/issues/198)).
- `ow doctor` checks a machine before it runs jobs: the engine answers and applies seccomp, and the guests' seccomp
  profile is the one this build ships. With `--image`, a canary run under the replay flags reports from inside the
  guest its user, capabilities, seccomp mode, writable paths, network and limits, and each must be what the runner
  sets. With `--weights`, a model's file and the llama-server build must be its pin's
  ([ADR 0048](docs/decisions/0048-doctor.md), [#200](https://github.com/professor3333/OrderWitness/issues/200)).
- The hosted reproduction ends with `ow doctor`, with the canary in the identixone-python (Python 3.6) and parse_it
  images it built. A failed check fails the run, and `doctor.json` joins the artifact (ADR 0010's amendment of
  2026-12-23).

### Fixed

- The threat model still counted 16 boundary probes, 13 failing without isolation, and had no row for the host's disk.
- The architecture page repeated its trust-model warning as a plain paragraph.

### Security

- Guests run under the engine's default seccomp profile less fourteen syscalls: `ptrace`, `process_vm_readv` and
  `process_vm_writev`, which the default allows on any kernel from 4.8; Linux native asynchronous I/O; `vmsplice`;
  `remap_file_pages`; `name_to_handle_at`; and `fanotify_mark`. The upstream profile is kept verbatim and pinned, and
  the guests' profile is derived from it in code
  ([ADR 0046](docs/decisions/0046-guest-seccomp-profile.md), [#187](https://github.com/professor3333/OrderWitness/issues/187)).
  A new boundary probe reads its own memory with `process_vm_readv`: the engine default allows it, the guests' profile
  refuses it, and it fails without isolation. 19 of 19 probes hold, and 16 fail without isolation.

### Results

- [The first scan of the 86 recipe image inventories](results/image-scan/README.md): 680 distinct packages asked about,
  232 with advisories, and advisories in every image, in locked packages and in the base images' `pip`, `setuptools`
  and `wheel`.
- [The benchmark under the guests' seccomp profile](results/guest-seccomp/README.md): all 76 incidents confirmed (4 of
  them when run again one at a time, after trials ran out of time on a loaded machine), all 16 bundles reproduced on a
  hosted runner and on this machine, and the locked set's 12 controls kept their kind. No trial failed because of the
  profile.
- A thirteenth published hosted run reproduced all 16 bundles with `ow 0.8.0` at the commit tagged `v0.8.0`
  ([record](results/reproduction/2026-12-23-github-hosted-2.json)).
- [The operating report on four development ledgers](results/operating-report/README.md): it flags exactly the five
  jobs the comparison's development run lost, finds every committed receipt with its digest, and gives the model run's
  decision counts.

## [0.8.0] - 2026-12-23

### Added

- `ow purge --ledger PATH [--days N] [--remove]` lists, and with `--remove` deletes, the guest output kept beside a
  ledger's receipts once its replay settled at least N days ago (default 7). Age comes from the ledger, not from file
  times. Outputs of replays still going are left alone, and the job still replays afterwards
  ([ADR 0044](docs/decisions/0044-guest-output-expires.md)).
- A case study of a rejected mechanism ([ljson](docs/case-studies/ljson.md)). Restoring a `data` binding rescues the
  victim 3 of 3, and three deciders claimed it as the cause over five days. The verifier signed order witness only for
  both distinct claims: once because the transfer's donor could not capture the binding, once because the transferred
  value gave a different failure. The study sets out why a rescue is necessary but not sufficient, the reading that
  fits all the controls, and what a single-handle verifier cannot test.
- A case study of a partial verdict ([wcraas_common](docs/case-studies/wcraas_common.md)), the mirror of ljson: a value
  whose transfer reproduces the failure, but whose restore does not rescue the victim. It walks through the signed five
  arms, what every job policy did on the incident, and why a cause spread over four keys cannot be claimed one key at a
  time.

### Changed

- A replay's receipt keeps what the guest printed in a file of its own (`NAME.out`), outside the digest the ledger
  commits, so the output can be removed without ending the job's replay. Backups leave these files out. The receipt
  format is unchanged, so 0.7.0 still reads a ledger written now. Receipts written earlier keep their output inside.
- `ow publish-check` posts a check only while GitHub shows its commit on a branch it was tested on
  ([ADR 0043](docs/decisions/0043-checks-follow-their-branch.md)). The branches are those of the commit's recorded
  workflow runs, or the one named with the new `--branch` option when no delivery recorded the commit. A deleted branch
  counts only if the commit reached the default branch. A commit a force-push dropped gets nothing posted, and its
  approval stays in force. A finding without a recorded delivery now needs `--branch`.

### Fixed

- The evaluation page said duplicate webhooks were not built. They are: a redelivery gets its first answer, and a
  second delivery of the same workflow run attempt is recorded as already recorded
  ([ADR 0031](docs/decisions/0031-webhook-intake.md)). The page now says so, and cites the force-push record for
  stale commits.

### Security

- A guest can no longer fill the host's disk through its output directory. The runner creates only the files the
  recorder writes, in a directory the guest cannot add to, and `--ulimit fsize` caps every file the guest writes at the
  scratch size (512 MiB). Two new boundary probes show it from inside the guest; 18 of 18 hold, and 15 fail without
  isolation. The controller also refuses an event stream over 64 MiB
  ([ADR 0002, amended](docs/decisions/0002-container-isolation-for-replays.md#amendments)).

### Results

- A check withheld after a real force-push, on the demo repository ([record](results/force-push/README.md)). A red run
  on a branch made for it was pulled, claimed and verified as mechanism supported, and its check approved. Then the
  branch was force-pushed back to `main`. `ow publish-check` posted nothing, because the commit was ahead of its
  branch. Once the branch held the commit again, the same approval posted one neutral check, and a third attempt said
  `already published`.
- A signed partial verdict on wcraas_common ([record](results/case-studies/README.md)). The polluter sets four
  environment variables, and the claim names one, `env:COTTONTAIL_HOST`. Its transfer reproduced the failure 3 of 3,
  but restoring it made the victim fail on the next assertion, 3 of 3, so the verifier signed order witness only, as
  the controller-side check had found on 2026-12-06. The site lists it under a new run, "case studies".
- A twelfth published hosted run reproduced all 16 bundles with `ow 0.7.0` at the commit tagged `v0.7.0`
  ([record](results/reproduction/2026-12-23-github-hosted.json)).

## [0.7.0] - 2026-12-23

### Added

- A `tests/security` tier with a hostile fixture project, run end to end
  ([ADR 0041](docs/decisions/0041-hostile-fixtures.md)). The project's source and output give orders to an agent; it
  holds a file named like a secret, a link to a file outside it, and state values built at run time. A real job runs it
  in containers with a model scripted to obey: a shell, the secret file by path, a decoy restored to a value of its own
  and a claim on the decoy are all refused before anything runs, and only the claim its receipts support stands.
  Nothing a test printed or built at run time reaches a prompt; injected source reaches one only after a read, in the
  data section. The verifier signs the decoy order witness only and the real key mechanism supported, and no canary
  appears in either verdict, the bundle, the job's report, ledger or trace. The threat model names these tests, and
  says that guest output stays in local receipts.
- A test that every relative link in the committed Markdown names a committed file or heading, and that every test the
  README, threat model, cards and guides cite by node ID exists. CONTRIBUTING asks changes to cite tests that way.
- `ow pull`, and `ow work --pull-secret-file`: deliveries taken from the GitHub App's own delivery log, so that nothing
  on the machine listens and no public forwarder is needed ([ADR 0042](docs/decisions/0042-pulling-deliveries.md),
  [#170](https://github.com/professor3333/OrderWitness/issues/170)). The log is read with the App's JWT. Each logged
  payload is serialized compactly and used only if those bytes carry the logged signature under the webhook secret; it
  then goes to the listener's own intake function, so a ledger fed both ways keeps one answer per delivery. Pulls go
  oldest first, by attempt ID, and an outage part way keeps what came before. The App guide shows both ways.

### Results

- Deliveries pulled from the App's log, with nothing listening ([record](results/pull-intake/README.md)). With the
  App's webhook pointing at an address that never answers, `ow pull` took the four deliveries GitHub had logged after
  the listener stopped, skipping the four it had stored. A red run on a branch of
  [`orderwitness-demo`](https://github.com/professor3333/orderwitness-demo) then reached a mechanism claim on
  `env:DEMO_GREETING_STYLE` in one `ow work --pull-secret-file` pass of 20 s, after 5 paid replays; a second pass pulled
  nothing and paid nothing. All 16 logged attempts serialized back to their signed bytes.

- The GitHub App was shown end to end on a repository the owner controls
  ([record](results/github-app-demonstration/README.md)). A failed CI run of
  [`orderwitness-demo`](https://github.com/professor3333/orderwitness-demo) went from webhook delivery, through one
  `ow work` pass of 19 s, to a mechanism claim on `env:DEMO_GREETING_STYLE` after 5 replays. The independent verifier
  signed it mechanism supported (15 of 15 arm outcomes), an offline replay reproduced it, and the accepted finding was
  posted, once, as a neutral check on that commit only. A second worker showed the job again from the ledger, paying
  for nothing. The failure was written on purpose, so this shows the integration, not diagnostic accuracy.
- Job policy 7 with the 1.5B, against its declaration
  ([record](results/job-loop-policy7/README.md), [ADR 0030](docs/decisions/0030-a-model-that-reads-code.md)). On the 8
  development incidents that reach a model, it located or read code on 4, verified no mechanism and made no mechanism
  claim, and took 59 replays against policy 6's 65, by restoring less. All three expectations held, and the decision
  rule keeps policy 6 as the model policy. One job, lost when the Mac slept past its lease, ran once more as declared.
- An eleventh published hosted run reproduced all 16 bundles with `ow 0.6.0` at the commit tagged `v0.6.0`
  ([record](results/reproduction/2026-12-22-github-hosted.json)), so the release that moved the ledger schema from 1
  to 6 still reproduces every published verdict on a clean machine.

### Changed

- A new `ow work` process skips the jobs that ended before it started, printing one line that counts them, instead of
  replaying each from its ledger ([ADR 0040, amended](docs/decisions/0040-delivery-worker.md#amendments),
  [#179](https://github.com/professor3333/OrderWitness/issues/179)). It names each delivery's job as `ow investigate
  --delivery` does, and resumes a job cut short as before. The replays cost nothing, but they printed the whole
  history and grew with the ledger, on every restart.
- Milestone 2 (runtime and retrieval) is marked done in the README: the job ledger resumes after a crash without paying
  twice, every span the code index returns resolves to its blob and lines, structure-aware and lexical retrieval were
  measured on development incidents, and policy 7 measured a model using them.

### Fixed

- A signed delivery of an allowlisted installation for an event other than `workflow_run` is ignored (200) and stored,
  not refused with 400 ([ADR 0031](docs/decisions/0031-webhook-intake.md)). GitHub sends a real App `check_suite` on
  every push once it has the Checks permission, and `installation` when it is installed, whatever it subscribes to; a
  400 listed each as a failed delivery, and an `installation` event was judged malformed. A delivery from another
  installation is still refused.

## [0.6.0] - 2026-12-22

### Added

- `ow cancel --ledger PATH RUN` cancels a job ([ADR 0027](docs/decisions/0027-cancelling-a-job.md), [#142]). It records
  a request in the ledger, and the run reserves nothing more. The job stops before its next replay or model call,
  freezes nothing and closes the run as cancelled, keeping every receipt. A run that no worker holds is closed at
  once, and what it left open is settled as resuming settles it.
- `ow backup --ledger PATH --to DIR` and `ow restore DIR --ledger PATH`
  ([ADR 0028](docs/decisions/0028-ledger-backup-and-restore.md), [#144]). A backup copies the database with SQLite's
  online backup API, so it is consistent while a job runs, then the receipts, decisions and frozen claims beside it. It
  checks that each one the ledger committed is there with its digest, and writes a manifest of every file's SHA-256
  last. A restore never overwrites and refuses a changed, missing or extra file. It then cancels every run that could
  still spend, because the original may have paid for steps after the backup.
- `ow status --ledger PATH [RUN] [--events]` ([#146]) reads a ledger without changing it, even while a job runs. It
  lists every run, or shows one run's lease, spending against every limit, reservations, attempts, what is in flight,
  a cancellation request and how it closed. `--events` adds the run's event log, which holds digests and charges but
  no guest output.
- A code index for the model's `locate` and `read` tools ([ADR 0029](docs/decisions/0029-code-index.md), [#149]). It
  parses every Python file in the job's tree with `ast`, never importing one, and keeps each definition's blob,
  qualname, kind, lines and literal facts: environment keys written and read, attributes written and names mentioned.
  `locate` ranks a literal writer before a definition that only mentions the name; `read` shows at most 100 numbered
  lines of an issued span after checking its file. Links, generated paths, secret-looking names and changed files are
  refused before anything is paid.
- Job policy 7, `ow investigate --model M --reads-code`
  ([ADR 0030](docs/decisions/0030-a-model-that-reads-code.md), [#149]). While the model chooses which handle to
  restore, it may also locate and read the job's code, at most 8 results and 50 lines at a time. Its next prompt holds
  the newest read's lines, numbered as in the file, within 1,536 estimated tokens of their own; earlier reads stay as
  one line each. A repeated locate or read is answered from its earlier step, unpaid, and makes no progress. A query
  spelled as a state handle matches the name it names. The index is built when the job starts, and a tree that is not
  the job's is refused. Without the option, a job runs policy 6 with the same digest as before, so the frozen
  comparison is unchanged.

- `ow intake` judges one GitHub webhook delivery as the listener will ([ADR 0031](docs/decisions/0031-webhook-intake.md),
  [#151]). The body's size and its `X-Hub-Signature-256` are checked before it is parsed, and nothing that fails them
  is stored. A signed delivery is then judged against an allowlist of installations, one repository each: only a
  completed, failed `workflow_run` of that repository, with its head in it and a full SHA, is recorded. A fork's run is
  refused. Every signed answer is stored in the ledger before it is given, so a redelivery gets the same answer, a
  known ID with another body is a conflict, and a run attempt is recorded once. Intake itself runs nothing: a
  delivery's job starts only through `ow investigate --delivery` or `ow work`.
- `ow serve` listens for deliveries ([ADR 0032](docs/decisions/0032-webhook-listener.md), [#151]). It binds a loopback
  address only, so exposing it takes a forwarder the owner chooses, and serves `POST /webhook` one request at a time.
  A request is bounded before its body is read: a length is required and at most 1 MiB, and a stalled connection is
  closed after 10 seconds. The response is the status code alone. A [guide](docs/operations/github-app.md) sets up a
  private App for one repository. `ow status --deliveries` lists the stored deliveries with their answers.
- `ow capture` turns a project's own recorded CI run into an incident
  ([ADR 0033](docs/decisions/0033-captured-incidents.md)), the first with provenance `captured`. The victim is the
  run's first failing test and the order every test that ran before it; the repository and commit are given, never
  read from the stream. A parallel run (`missing_worker_order`), a cut-short session, a collection error, a failure
  without a signature or a predecessor that did not pass every phase gives a reason and no incident. A
  [guide](docs/operations/recording-ci.md) shows a project's CI job with the recorder pinned by SHA-256.
- `ow fetch` downloads and captures the stream each recorded delivery's run kept
  ([ADR 0034](docs/decisions/0034-fetching-a-recorded-stream.md)). As a GitHub App, it asks for a token limited to the
  delivery's repository and Actions read, requires exactly one unexpired `orderwitness-events` artifact of the
  delivery's run, repository and commit, follows GitHub's redirect without the token, and opens the archive in
  memory, at most 32 MiB. The ledger (schema 4) records each fetch once with its reason; the stream and incident are
  kept beside it by SHA-256, and `ow backup` checks and copies them. An outage records nothing, so fetching again
  retries. `ow status --deliveries` shows each recorded delivery's fetch.
- `ow approve-check` and `ow publish-check` post an accepted finding to its commit as an advisory GitHub check
  ([ADR 0035](docs/decisions/0035-advisory-check.md)). The check is rendered from a signed bundle checked against a
  trusted verifier key: the verdict, node IDs, handle, each arm's counts and the bundle's digests. Its conclusion is
  always `neutral`. The owner approves the exact check by its digest for 1 to 168 hours, and only for a bundle whose
  decision in force is `accepted`. The ledger (schema 5) records approvals and publications; a publication is
  recorded before GitHub is asked, and a lost answer is looked up by the check's `external_id` before anything is
  posted again. `ow status --checks` lists them.
- `ow snapshot` downloads the source of each captured delivery's commit
  ([ADR 0036](docs/decisions/0036-commit-snapshots.md)). As the App, it asks for a token limited to the repository and
  Contents read, requires the archive's header to name the commit, decompresses it within 256 MiB, and checks every
  entry before writing any. Entries must be relative paths, unique ignoring case, and only files, directories and
  symlinks that stay in the tree. The tree is kept read-only beside the ledger under its digest, for a job's
  `--project`. The ledger (schema 6) keeps every attempt: only a refusal is tried again, and a missing tree is
  downloaded again and must match. `ow status --deliveries` shows each captured commit's snapshot.
- `ow investigate --delivery ID --profiles PATH` runs a captured delivery as a job
  ([ADR 0037](docs/decisions/0037-jobs-from-deliveries.md)). It takes the incident and the commit's snapshot from the
  ledger, each checked against its recorded digest. It runs them on the image the owner's profiles file approves for
  the repository, named by content ID with the dependency files it was built from. A commit that changed one of those
  files is refused before any run. A container test runs the whole path from a recorded red run to a mechanism claim.
- `--trace PATH` on `ow investigate` and `ow-verifier verify` appends OpenTelemetry spans to a local file as OTLP JSON
  lines ([ADR 0038](docs/decisions/0038-traces.md), [guide](docs/operations/tracing.md)). Spans cover the job, each
  decision's context pack, model request and validation, each tool call and metered replay, phase changes, and the
  verifier's trials. They carry identifiers, digests, codes and timings only. `ow traces` summarizes a file. Adds the
  `opentelemetry-api` and `opentelemetry-sdk` dependencies.
- `ow work`, a worker that takes recorded deliveries through `ow fetch`, `ow snapshot` and `ow investigate
  --delivery` in one pass, or one pass every `--every` seconds ([ADR 0040](docs/decisions/0040-delivery-worker.md)).
  A delivery the profiles do not admit yet is reported once and kept for a later pass, a finished job is not run again
  by the same worker, and an outage ends the pass rather than the worker. It never publishes or asks a model, and a
  lock keeps it to one worker per ledger. A container test takes a recorded red run to its claim in one pass.
- A rollback procedure ([ADR 0039](docs/decisions/0039-rolling-back-a-release.md),
  [guide](docs/operations/rollback.md)), rehearsed from `b079779` back to 0.5.0 and forward again
  ([record](results/rollback/README.md)). 0.5.0 refused the schema 6 ledger in 0.41 s without changing it, made the
  same parse_it claim in a new ledger, and replayed three signed bundles to their verdicts; the newer build then
  replayed its job from the ledger it had kept, paying for nothing.

### Changed

- The `ci` job may run for 30 minutes, not 20. Over the last 60 completed runs, successful ones took 11 to 17 minutes,
  and on one slow runner the job reached 20 minutes with every test passing so far and was cancelled.
- The ledger's schema is version 6. Version 2 adds a table of cancellation requests, version 3 webhook deliveries,
  version 4 fetches, version 5 approvals and publications, and version 6 snapshots. An older ledger opens by having
  the tables added. Earlier builds, 0.5.0 included, refuse a newer one without changing it, so the upgrade cannot be
  undone on the same ledger: take `ow backup` first, or keep the ledger aside for rolling forward
  ([ADR 0039](docs/decisions/0039-rolling-back-a-release.md)). Policy 6's 24 jobs replay exactly from copies of their
  version 1 ledgers.

### Fixed

- The README's isolation table said no container outlives its run. A run killed outright, by `SIGKILL` or by the host
  for memory, leaves its container behind, as one did in the cancellation demonstration; `ow sweep` finds it. ADR 0002
  records the gap.

### Results

- Writer recall of the code index on the development incidents ([results](results/code-index/README.md)), as
  declared beforehand: for 5 of the 11 verified handles, `locate` put the polluter's writer among its first five
  results, against 3 for a plain text search, so the work goes on to offering the tools to a model. The measurement
  also showed the index refusing 91 files as secret-looking by a rule that matched any part of a name; judged by
  words, it refuses 3, with no unit's result changed.
- Backup and restore on real ledgers ([results](results/ledger-backup/README.md)). Policy 6's three ledgers were backed
  up and restored, and their 24 jobs replay identically from the copies, paying for nothing. A backup taken while a
  job ran held three committed replays and a fourth in flight; the job went on to 11 in the original. Run again on the
  restored copy, the job closed as cancelled instead of paying for the replays the original ran after the backup.
- Cancellation on a real incident, in containers ([results](results/cancellation/README.md)). A live job stopped before
  its next replay and closed its own run. The run of a worker killed during a replay was closed by `ow cancel` once the
  lease ended, and the replay in flight was charged in full.
- A tenth published hosted run reproduced all 16 bundles at the commit tagged `v0.5.0`
  ([record](results/reproduction/2026-12-21-github-hosted.json)). The workflow's first scheduled run, on a Monday, also
  reproduced all 16, nine hours after its slot; as the policy says, it stays a workflow artifact.

## [0.5.0] - 2026-12-21

### Added

- Recipes and benchmark incidents for 20 more repositories, from screening positions 120 to 154. All 20 are held out.
- A locked evaluation set ([ADR 0023](docs/decisions/0023-locked-evaluation-set.md), [#119]): the 24 held-out incidents
  that were never read for their state, and 12 negative controls with recipes of their own. A test fails if a locked
  incident changes, or if published results show a policy run on one ([set](benchmark/locked/README.md)).
- `ow-curate control` builds a negative control in a container, and keeps it only when every replay agrees with its kind.
- `ow investigate --strategy ddmin`, the plain search of the paired comparison
  ([ADR 0025](docs/decisions/0025-comparison-arms.md), [#122]). It narrows the order without ranking any test, then
  restores every handle of the job. The default search and the digests of earlier policies do not change.
- `ow investigate --model-decides`, the comparison's other two model arms ([#122]). With `answer`, the model names the
  polluter and the state once, and nothing in the job tests it, so the report calls it a nomination. With `replays`, the
  model chooses every replay after the first two. The default, `handles`, is unchanged.
- `ow existing-tool`, the comparison's last arm ([#122]): the pinned detect-test-pollution on the captured order, in the
  same container boundary as a replay. Its report keeps only the tool's own progress lines, and a named polluter is
  checked with `ow witness` like any other.

### Changed

- Job policy 6 ([ADR 0024](docs/decisions/0024-claim-only-what-was-rescued.md)). A model is offered a mechanism claim
  only for a handle whose restore has rescued the victim in the same job, and the system prompt (now v3) says so. The
  submission gate keeps its check, and the fixed policy chooses as before ([#114]).

### Fixed

- A replay whose `ow` process is killed outright, for example by `SIGKILL`, cannot remove its container. `ow sweep` lists
  the labelled containers old enough that no run still going can own them, an hour by default, and `--remove` removes
  them. Younger containers are left alone, so two runs at once never remove each other's ([#130]).
- When a replay of a drawn order hit its time limit or crashed, `ow-curate` also dropped the sampled tests it had never
  reached, as if each had failed. It now drops only tests that ran. This applies from screening position 130, and
  recorded outcomes do not change ([#120]).
- `ow investigate --replay` refused a finished job if one of its replays had been lost, for example because a container
  could not start. It now shows the failure the job saw. A job resumed after such a loss no longer pays for that replay
  a second time ([#124]).

### Results

- Screening positions 120–129: 6 of 10 reproduced, so 57 of 129. Every image built natively. HARK confirmed only on its
  third victim, because the first two victims' orders run past the 15-second replay limit. 25 incidents are now held
  out, 24 of them never read for their state, the number the blueprint's locked evaluation asks for
  ([results](results/screening/README.md#thirteenth-batch-positions-120129), [#115]).
- Screening positions 130–139: 5 of 10 reproduced, so 62 of 139. pytidy ran on the first Python 3.9 guest. The five
  new incidents are held out, outside the locked set, which stays as it was
  ([results](results/screening/README.md#fourteenth-batch-positions-130139), [#132]).
- Screening positions 140–149: 6 of 10 reproduced, so 68 of 149. freezegun's image is built for amd64. A new ADR 0008
  note, pushed before the first draft, leaves out a package that only the tests import and no file declares. The six
  new incidents are held out, outside the locked set
  ([results](results/screening/README.md#fifteenth-batch-positions-140149), [#135]).
- Screening positions 150–154, the last of the pre-registered sample: 3 of 5 reproduced, so 71 of 154. Every sampled
  repository now has a recorded outcome. The three new incidents are held out, outside the locked set
  ([results](results/screening/README.md#last-batch-positions-150154), [#138]).
- Job policy 6, declared before the run and checked on the 8 development incidents that reach a model. The fixed policy
  was unchanged and the 7B kept its three verified mechanisms, so policy 6 is frozen for the paired comparison. The 1.5B
  still verifies none, and the 7B added a claim on ljson that the verifier does not support
  ([results](results/job-loop-policy6/README.md), [#114]).
- The plain search against the fixed policy, declared before the run, on 37 development incidents. Both verified the same
  11 mechanisms. The fixed policy needed 283 replays and the plain search 326, so the fixed policy is the method the
  model is compared with ([results](results/job-loop-plain/README.md), [#122]).
- The existing tool on the same 37 development incidents, declared before the run. detect-test-pollution named the fixed
  policy's polluter on all 25 it could run on, in 158 pytest runs, and `ow witness` established each pair. It was not
  run on the 10 on Python 3.6, and it broke on the 2 whose pytest is older than 4.2
  ([results](results/existing-tool-dev/README.md), [#122]).
- Finding the 12 controls took 22 tries on 19 screened repositories, in an order fixed before the first one ran
  ([results](results/locked-set/README.md)).
- A ninth published hosted run reproduced all 16 bundles at the commit tagged `v0.4.0`
  ([record](results/reproduction/2026-12-19-github-hosted.json)). The page now also names an earlier run at `0cfa506`
  that reproduced all four bundles of its time and had not been mentioned.

## [0.4.0] - 2026-12-19

### Added

- A second pinned local model, Qwen2.5-Coder-7B-Instruct Q4_K_M, the blueprint's primary model. `ow model-smoke` and
  `ow investigate --model` accept it like the 1.5B ([ADR 0015](docs/decisions/0015-local-inference.md#amendments),
  [#75]).
- Recipes and benchmark incidents for 19 more repositories, from screening positions 70 to 119. All 19 are held out.

### Changed

- Job policy 5 ([ADR 0022](docs/decisions/0022-what-a-job-shows-its-model.md)). A model is no longer shown how long a
  replay took, and the `evidence` action has no `duration` field; a job's report gives the time at the end of each
  replay's line ([#108]). A model may restore, or claim as the mechanism, only a handle the witnessed polluter writes
  or was seen to change ([#109]). The fixed policy chooses as before.
- The evidence explorer names the model behind each job, and shows a signed verdict on the job whose claim was signed,
  whichever arm made it. A signed verdict that no job claimed now stops the build.
- The screening ledger records a sample position that repeats an earlier repository and revision as a `duplicate`
  of it, which is not screened again and stays out of the yield. The sample has one: serpextract appears at positions
  52 and 86, spelled once with a trailing slash ([ADR 0008](docs/decisions/0008-pre-registered-screening.md#amendments),
  [#99]).

### Fixed

- The dataset card and the benchmark index said that drafted orders leave out other recorded victims. Only the
  hand-screened ones do: 8 of the 52 incidents from the sample hold at least one, which passes in its place.
- A job whose references only hit the replay time limit now closes as `timed_out`. It used to close as
  `not_reproducible`, which says the failure was checked when it was not. It is still inconclusive, and published
  records keep their reason (ADR 0016, amended, [#96]).
- The container tests give each trial 60 s, not the product's 15 s, so a slow container start on a busy CI runner no
  longer fails a test about verdicts ([#93]). The tests of the limit itself keep their own limits, and a test requires
  every module that builds a container runner to get the test limit.

### Results

- Job policy 5, declared before the run and checked on the 8 development incidents that reach a model. The fixed
  policy's claims and replay counts did not change, three fresh runs of the 1.5B on two incidents sent identical
  prompts, and no decision could name another test's handle. One of the 7B's two jobs timed out before the model was
  asked, so that part stays untested ([results](results/job-loop-policy5/README.md), [#108], [#109]).
- Both local models in job policy 4, declared before the run: on the 8 of 32 development incidents that reach a model,
  the 7B made the fixed policy's three verified mechanism claims and the 1.5B none of them. Neither found one the policy
  had missed, so the fixed policy stays the default. With the 7B loaded, replays on the 8 GB host slowed, and two jobs
  closed on timeouts ([results](results/job-loop-models/README.md), [#75]).
- Changing only the replay times in a prompt changed 4 of 80 first choices by the 1.5B and 0 of 40 by the 7B
  ([results](results/job-loop-models/README.md#replay-times-can-change-what-the-15b-decides), [#108]).
- The 7B at the decision boundary: 10 of 10 replies accepted, at a median of 12.2 s against the 1.5B's 1.9 s
  ([results](results/model-smoke/README.md)).
- An eighth hosted run reproduced all 16 published bundles at the commit tagged `v0.3.0`
  ([record](results/reproduction/2026-12-15-github-hosted.json)).
- Held-out search on screening batch 7: five ties, since no test before any of the five victims writes shared state
  that the static reading can see. Across 33 held-out incidents, ranked search has 8 wins, 24 ties and 1 loss
  ([results](results/search-heldout/README.md#seventh-batch-2026-12-16)).
- Job policy 4 on those five held-out incidents, declared before the run (ADR 0020, stage 4): two mechanisms verified,
  `attr:engfmt:Spacer` and a dict in policyuniverse's test module, both reached through observed attributes; two order
  witnesses; and one job closed inconclusive when its captured order hit the 15 s replay limit twice ([#96]). Policy
  3's rule would have explained none of the five ([results](results/job-loop-policy4-heldout/README.md)).
- Screening positions 70–79 of the pre-registered sample: 6 of 10 reproduced (impedance.py, jupyter-sigplot,
  compilertools, python-httpproblem, Verifone and pythondi), so 38 of 80. Each became a recipe and a benchmark
  incident, re-confirmed on an image rebuilt from its recipe. The six are the next held-out set
  ([results](results/screening/README.md#eighth-batch-positions-7079), [#83]).
- Screening positions 80–89: 2 of 9 reproduced (PySyncDroid and devtracker), so 40 of 89; position 86 repeats
  position 52's repository and is recorded as a duplicate. Four more repositories reproduced a pair, but the
  reconstructed orders brought in tests that clean the state. The two new incidents join the held-out set
  ([results](results/screening/README.md#ninth-batch-positions-8089), [#99]).
- Screening positions 90–99: 2 of 10 reproduced (colltools and py_ev), so 42 of 99. Three more repositories
  reproduced their pairs, but lost the incident to the reconstructed order: tests in the order that clean the state
  (py-autodoc), a rescuing test drawn before the polluter (fooof), or a quarter of the suite skipping without the
  network (firestore). ADR 0008 notes that a recorded pair outside the CI's test directory gets the whole tree
  collected. The two new incidents join the held-out set
  ([results](results/screening/README.md#tenth-batch-positions-9099), [#102]).
- Screening positions 100–109: 2 of 10 reproduced (py-vkontakte and plai), so 44 of 109. Three more repositories
  reproduced their pairs, but lost the incident to the reconstructed order: rescuing tests (feature_engine and
  pyatlasclient, a fork of position 81's repository) and Mattermost tests that fail offline (mmpy_bot). Four failed on
  runner limits: no `git` in the guest, a package only under `src/`, the recorder's options read by a test's own
  argument parser, and pytest 3.7's `::()::` node IDs. ADR 0008 notes that a fork is screened as its own repository
  and that a package only under `src/` cannot be imported in the guest. The two new incidents join the held-out set
  ([results](results/screening/README.md#eleventh-batch-positions-100109), [#104]).
- Screening positions 110–119: 7 of 10 reproduced (jackfruit, base10, qgrid, docker-pretty-ps, filestack-python, nodal
  and Tale), so 51 of 119. torchpwl reproduced its pair, but its tests share one random stream, so any reconstructed
  order shifts the victim's draws. domain2idna's polluters fail alone, and PyRedisEasyIO's source is gone. ADR 0008
  notes three dependency cases. The seven new incidents join the held-out set
  ([results](results/screening/README.md#twelfth-batch-positions-110119), [#106]).

## [0.3.0] - 2026-12-15

### Added

- ADR 0020, accepted: attribute handles observed at run time and issued to jobs. Only the names of changed
  attributes leave the guest, never values. It is built in stages, each with a rule that stops the work ([#71]).
- Recipes for engfmt, sporco, PyJsonFriendly, l293d and policyuniverse, with one benchmark incident each.
- Attribute observation, stage 1 of ADR 0020. With `--ow-observe`, the recorder reports which of the project's
  attributes changed before a node, by name only, and both runners accept `observe=`. Attributes of a module that
  was unloaded are counted, not named ([#71]).
- Job policy 4, stage 2 of ADR 0020. After the search, a job replays the witnessed pair once more with observation
  on, and issues each attribute that changed as a handle the polluter writes, restored after its environment keys.
  Only the fixed policy observes: no model is offered it, and a model decision asking for it is refused ([#71]).
- The evidence explorer, a static page on GitHub Pages (ADR 0021). It lists every signed verdict, job, screened
  repository and reproduction, each linked to its committed record. The builder, `python -m orderwitness.explorer`,
  checks every verdict's signature against the published key, and fails rather than publish one that does not
  check. The `site` workflow publishes the page from `main` with no secret, then checks the live site.
- A test that every workflow pins its actions to commits, starts with read-only contents and reads no secret.
- A model card for the job loop's decision model, a dataset card for the benchmark incidents, and a threat model
  that names the control and the test behind each threat (`docs/`).
- An issue form for a published result that looks wrong: a verdict that does not check, a bundle that does not
  replay, or a mechanism that another value explains.

### Changed

- The `reproduce` workflow also runs every Monday, so a published bundle that stops reproducing on a clean runner,
  or an upstream source that disappears, is seen within a week. The README's badge shows its last run
  (ADR 0010, amended).
- Releases are no longer marked as pre-releases, so the repository shows the newest one as its latest release. A 0.x
  version still says the interface can change, and `v1.0.0` still waits for the release gates. The release notes now
  end with the pull requests merged since the previous release (ADR 0018, amended).
- The README is a project page now:
  - why the tool exists, and results at a glance;
  - a quick start that runs one job and has its claim verified;
  - what each verdict means, how it works, and a project status checklist;
  - its limitations.

  The detail moved to two new pages:
  - `docs/evaluation.md` sets each acceptance gate of the design against what is measured, with the source of every
    number, and lists what is not measured yet;
  - `docs/architecture.md` covers the processes, the trust boundaries, all 16 isolation probes and every component.
- The contributing guide says how to help: outside pull requests are not merged, because one author is accountable
  for every commit; issues are the way in, and the changelog credits the issue that leads to a change.

### Fixed

- Links in the release notes to files in the repository now point at the file at the release's tag. Written relative
  to the changelog, they resolved against the release page and led nowhere.

### Results

- **Job policy 4 on the 32 development incidents, declared before it ran: 9 verified mechanisms, up from 4.**
  - Policy 3's polluter on all 32.
  - The verifier supported nine of ten mechanism claims. They include the four attribute mechanisms first signed by
    hand (crom, django-hug, pyMeterBus, terrascan), now reached by the job, and a new one on chuda.
  - ljson's claim was refused: the transfer could not run, because the donor never loads the claimed binding's
    module.
  - 247 replays, against 193 for policy 3.
  - Six jobs whose lease expired while the host slept were refused by the ledger, then rerun. The lost attempts are
    published.
  - Stage 3's stop rule passes ([results](results/job-loop-policy4/README.md), [#71]).
- **Stage 1 of ADR 0020 passed on the 32 development pairs:** observing changed no outcome (32 of 32 failed 3/3 in
  both arms), took at most 0.127 s of the 15 s replay limit, and named all four signed attribute handles exactly
  ([results](results/attribute-observation/stage-1/README.md), [#71]).
- **Screening batch 7, positions 60–69: 5 of 10 reproduced,** so 32 of 70 screened repositories overall. Two
  recorded polluters fail alone, one project's pytest is too old for the runner, one repository is gone and one needs
  a compiler. The five new incidents are held out for the next job policy ([#73]).

## [0.2.0] - 2026-12-15

### Added

- A contributing guide: setting up, making a change, the rules for evidence and results, and what may be committed.
- A pull request template with the project's checks, and issue forms for bug reports and feature requests. Security
  reports are sent to private vulnerability reporting instead.
- `ATTRIBUTION.md`: the iPFlakies dataset notice, every replayed project at its revision with its license, and the
  model's source and license. A unit test keeps it in step with the recipes and the model pin.
- ADR 0019: job policy 3, the order of restores and the credential spellings.
- `CITATION.cff`, which GitHub shows as "Cite this repository". A unit test keeps its version and date equal to the
  package's and its changelog's.
- A unit test checks that the README's install command names the current release, and the release steps list every
  file a version bump touches.

### Changed

- The security policy names the supported versions: the latest release and `main`.
- **Job policy 3.** With no model, the polluter's keys are restored in a new order: a key the victim's code names
  first, then the keys that share most words with the victim's node ID, then issue order. Before, they went in issue
  order alone ([#70]). Policy 3 also covers the credential names now refused ([#69]), so a job run under policy 2 is
  a different job.

### Security

- The credential-name policy now denies names containing `PASS` or `PWD`, such as `DB_PASS`, `PASSPHRASE` and
  `DB_PWD`. Before, it matched only `PASSWORD` and `PASSWD`, so a job could issue a handle like `COTTONTAIL_PASS`.
  Values never left the guest ([#69]).

### Results

- **Job policy 3 on the 13 development incidents,** with its expected outcomes committed before the run, which it
  matched exactly: the same 3 mechanism claims and 10 order witnesses, config-better's mechanism with one restore
  instead of three, and 83 replays in all instead of 86. The three mechanisms were verified and signed again.
- **Job policy 3 on 19 held-out incidents,** declared before the run: the same polluter as ranked search on all 19,
  and one mechanism claim, clashogram's `env:LANG`, verified and signed. The other 18 ended as order witnesses,
  because only clashogram's polluter writes an environment key the static reading names ([#72]).

## [0.1.0] - 2026-12-14

The first release: everything from the first commit to the searching job loop (pull requests #1–#66).

### Added

#### Recording and replay

- Strict domain models for incidents, failure signatures, receipts and verdicts ([#1]).
- An in-guest pytest recorder that captures the actual order, each phase and the normalized failure signature ([#2]).
  It is tested in CI under old guests (Python 3.8 with pytest 6.2 and 4.6) ([#5]).
- A fresh-process runner with typed receipts, process-group cleanup and bounded output ([#3]). An isolated container
  runner with no network and a read-only source, checked from inside the guest ([#6]). Writable scratch copies
  behind the read-only source ([#29]).
- `ow witness`, the 3×3 order-witness check ([#4]); `ow confirm` and `ow collect` ([#8]); provenance labels and a
  safe per-project test environment ([#9]).

#### Mechanism verification

- Restore, transfer and capture of an environment key at the victim's boundary, with values never leaving the guest
  ([#12]).
- The five-arm mechanism check and `ow verify` ([#13]). Module-attribute state handles, restored in place ([#41]).
- An independent verifier that signs every verdict: `ow freeze`, then `ow-verifier verify`, then `ow check` ([#19]).
- Evidence bundles that a reviewer can replay offline: `ow export`, `ow replay` and `ow review` ([#21]).

#### Search

- `ow search`, order-preserving narrowing to the polluter ([#17]).
- Ranked search, which tests the static reading's suspects first ([#23]). The reading also covers implicit setup and
  `pkg.os.environ` ([#40]).

#### Curation and reproduction

- `ow-curate`, the pre-registered screening of iPFlakies candidates ([#25]).
- `make reproduce` and `ow-verifier doctor` ([#31]). A hand-started reproduction workflow on a clean GitHub-hosted
  runner ([#32]).

#### Agent runtime

- The job ledger: worst-case reservations, fenced leases and crash reconciliation ([#59]). `ow search --ledger`
  ([#60]).
- Typed tool actions, per-job handles, and a registry that refuses a bad action before dispatch ([#61]).
- The model boundary: a provider contract, a scripted stand-in model, and decisions metered through the ledger
  ([#62]). Probe and evidence handlers, paid for through the ledger ([#63]).
- A pinned local model (Qwen2.5-Coder-1.5B-Instruct Q4_K_M on llama.cpp), held to a grammar per job, and
  `ow model-smoke` ([#64]).
- `ow investigate`, which runs one incident as a ledger job ([#65]). Its fixed policy searches for the polluter first,
  and a model only chooses which written key to restore ([#66]).

#### Release

- `release.yml` and `python -m orderwitness.release`. A version tag builds, checks and publishes a GitHub Release,
  with notes taken from this changelog.

### Changed

- The CLI rejects bad input with a concise reason instead of a traceback ([#15]).
- A failing container verifier test says which trials disagreed ([#44]).
- The README leads with the first result and a runnable quick start ([#11]).

### Fixed

- A timed-out container could outlive its run ([#7]). Containers are now created before the timed run, so a timeout
  cannot orphan one ([#35]).
- An unresponsive container engine is reported as an infrastructure failure, not a traceback ([#27]).

### Results

- **Milestone 0.** parse_it ([#10]) and identixone-python ([#16]) were reproduced in their full repositories.
- **Signed mechanisms on eight repositories:** parse_it ([#14], [#20]), identixone-python ([#20]), config-better
  ([#37]), django-hug ([#42]), terrascan and pyMeterBus ([#47]), crom ([#51]) and clashogram ([#57]). Each claim has a
  near-miss control that ends as order witness only. All sixteen verdicts are signed, and each is published as an
  evidence bundle ([#22] and the pull requests above).
- **Screening:** 27 of the first 60 repositories in the pre-registered order became confirmed incidents ([#26],
  [#30], [#34], [#45], [#49], [#53], [#55]).
- **Search:** plain narrowing found a recorded polluter on all four early incidents ([#18]). Ranked search took
  3 replays where plain narrowing took 7–8 ([#24]). On 28 held-out incidents it had 8 wins, 19 ties and 1 loss
  ([#28], [#39], [#46], [#50], [#54], [#56]).
- **Clean-machine reproduction:** every published bundle reproduced on a GitHub-hosted runner, sixteen of sixteen in
  the latest run ([#33], [#36], [#38], [#43], [#48], [#52], [#58]).
- **Job loop, on thirteen development incidents:**
  - The searching fixed policy made thirteen claims. Three are mechanisms, all signed.
  - The 1.5B model lost one of those mechanisms ([#66]).

[Unreleased]: https://github.com/professor3333/OrderWitness/compare/v0.16.0...HEAD
[0.16.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.16.0
[0.15.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.15.0
[0.14.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.14.0
[0.13.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.13.0
[0.12.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.12.0
[0.11.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.11.0
[0.10.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.10.0
[0.9.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.9.0
[0.8.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.8.0
[0.7.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.7.0
[0.6.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.6.0
[0.5.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.5.0
[0.4.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.4.0
[0.3.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.3.0
[0.2.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.2.0
[0.1.0]: https://github.com/professor3333/OrderWitness/releases/tag/v0.1.0
[#1]: https://github.com/professor3333/OrderWitness/pull/1
[#2]: https://github.com/professor3333/OrderWitness/pull/2
[#3]: https://github.com/professor3333/OrderWitness/pull/3
[#4]: https://github.com/professor3333/OrderWitness/pull/4
[#5]: https://github.com/professor3333/OrderWitness/pull/5
[#6]: https://github.com/professor3333/OrderWitness/pull/6
[#7]: https://github.com/professor3333/OrderWitness/pull/7
[#8]: https://github.com/professor3333/OrderWitness/pull/8
[#9]: https://github.com/professor3333/OrderWitness/pull/9
[#10]: https://github.com/professor3333/OrderWitness/pull/10
[#11]: https://github.com/professor3333/OrderWitness/pull/11
[#12]: https://github.com/professor3333/OrderWitness/pull/12
[#13]: https://github.com/professor3333/OrderWitness/pull/13
[#14]: https://github.com/professor3333/OrderWitness/pull/14
[#15]: https://github.com/professor3333/OrderWitness/pull/15
[#16]: https://github.com/professor3333/OrderWitness/pull/16
[#17]: https://github.com/professor3333/OrderWitness/pull/17
[#18]: https://github.com/professor3333/OrderWitness/pull/18
[#19]: https://github.com/professor3333/OrderWitness/pull/19
[#20]: https://github.com/professor3333/OrderWitness/pull/20
[#21]: https://github.com/professor3333/OrderWitness/pull/21
[#22]: https://github.com/professor3333/OrderWitness/pull/22
[#23]: https://github.com/professor3333/OrderWitness/pull/23
[#24]: https://github.com/professor3333/OrderWitness/pull/24
[#25]: https://github.com/professor3333/OrderWitness/pull/25
[#26]: https://github.com/professor3333/OrderWitness/pull/26
[#27]: https://github.com/professor3333/OrderWitness/pull/27
[#28]: https://github.com/professor3333/OrderWitness/pull/28
[#29]: https://github.com/professor3333/OrderWitness/pull/29
[#30]: https://github.com/professor3333/OrderWitness/pull/30
[#31]: https://github.com/professor3333/OrderWitness/pull/31
[#32]: https://github.com/professor3333/OrderWitness/pull/32
[#33]: https://github.com/professor3333/OrderWitness/pull/33
[#34]: https://github.com/professor3333/OrderWitness/pull/34
[#35]: https://github.com/professor3333/OrderWitness/pull/35
[#36]: https://github.com/professor3333/OrderWitness/pull/36
[#37]: https://github.com/professor3333/OrderWitness/pull/37
[#38]: https://github.com/professor3333/OrderWitness/pull/38
[#39]: https://github.com/professor3333/OrderWitness/pull/39
[#40]: https://github.com/professor3333/OrderWitness/pull/40
[#41]: https://github.com/professor3333/OrderWitness/pull/41
[#42]: https://github.com/professor3333/OrderWitness/pull/42
[#43]: https://github.com/professor3333/OrderWitness/pull/43
[#44]: https://github.com/professor3333/OrderWitness/pull/44
[#45]: https://github.com/professor3333/OrderWitness/pull/45
[#46]: https://github.com/professor3333/OrderWitness/pull/46
[#47]: https://github.com/professor3333/OrderWitness/pull/47
[#48]: https://github.com/professor3333/OrderWitness/pull/48
[#49]: https://github.com/professor3333/OrderWitness/pull/49
[#50]: https://github.com/professor3333/OrderWitness/pull/50
[#51]: https://github.com/professor3333/OrderWitness/pull/51
[#52]: https://github.com/professor3333/OrderWitness/pull/52
[#53]: https://github.com/professor3333/OrderWitness/pull/53
[#54]: https://github.com/professor3333/OrderWitness/pull/54
[#55]: https://github.com/professor3333/OrderWitness/pull/55
[#56]: https://github.com/professor3333/OrderWitness/pull/56
[#57]: https://github.com/professor3333/OrderWitness/pull/57
[#58]: https://github.com/professor3333/OrderWitness/pull/58
[#59]: https://github.com/professor3333/OrderWitness/pull/59
[#60]: https://github.com/professor3333/OrderWitness/pull/60
[#61]: https://github.com/professor3333/OrderWitness/pull/61
[#62]: https://github.com/professor3333/OrderWitness/pull/62
[#63]: https://github.com/professor3333/OrderWitness/pull/63
[#64]: https://github.com/professor3333/OrderWitness/pull/64
[#65]: https://github.com/professor3333/OrderWitness/pull/65
[#66]: https://github.com/professor3333/OrderWitness/pull/66
[#69]: https://github.com/professor3333/OrderWitness/issues/69
[#70]: https://github.com/professor3333/OrderWitness/issues/70
[#71]: https://github.com/professor3333/OrderWitness/issues/71
[#72]: https://github.com/professor3333/OrderWitness/issues/72
[#73]: https://github.com/professor3333/OrderWitness/issues/73
[#75]: https://github.com/professor3333/OrderWitness/issues/75
[#93]: https://github.com/professor3333/OrderWitness/issues/93
[#96]: https://github.com/professor3333/OrderWitness/issues/96
[#83]: https://github.com/professor3333/OrderWitness/issues/83
[#99]: https://github.com/professor3333/OrderWitness/issues/99
[#102]: https://github.com/professor3333/OrderWitness/issues/102
[#104]: https://github.com/professor3333/OrderWitness/issues/104
[#106]: https://github.com/professor3333/OrderWitness/issues/106
[#108]: https://github.com/professor3333/OrderWitness/issues/108
[#109]: https://github.com/professor3333/OrderWitness/issues/109
[#114]: https://github.com/professor3333/OrderWitness/issues/114
[#115]: https://github.com/professor3333/OrderWitness/issues/115
[#119]: https://github.com/professor3333/OrderWitness/issues/119
[#120]: https://github.com/professor3333/OrderWitness/issues/120
[#122]: https://github.com/professor3333/OrderWitness/issues/122
[#124]: https://github.com/professor3333/OrderWitness/issues/124
[#130]: https://github.com/professor3333/OrderWitness/issues/130
[#132]: https://github.com/professor3333/OrderWitness/issues/132
[#135]: https://github.com/professor3333/OrderWitness/issues/135
[#138]: https://github.com/professor3333/OrderWitness/issues/138
[#142]: https://github.com/professor3333/OrderWitness/issues/142
[#144]: https://github.com/professor3333/OrderWitness/issues/144
[#146]: https://github.com/professor3333/OrderWitness/issues/146
[#149]: https://github.com/professor3333/OrderWitness/issues/149
[#151]: https://github.com/professor3333/OrderWitness/issues/151
