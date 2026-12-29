// The OrderWitness evidence explorer. It reads data/evidence.json from its own host and
// renders it with DOM calls only, never as HTML, so no record can inject markup.
"use strict";

const REPO = "https://github.com/professor3333/OrderWitness";
const ARMS = ["alone", "pair", "restore", "sham", "transfer"];
const VERDICT_TEXT = {
  mechanism_supported: "mechanism supported",
  order_witness_only: "order witness only",
  inconclusive: "inconclusive",
  stale: "stale",
};
const RUN_TEXT = {
  "signed": "declared claims and controls",
  "job-loop": "job loop, policy 1",
  "job-loop-search": "job loop, policy 2",
  "job-loop-policy3": "job loop, policy 3",
  "job-loop-heldout": "job loop, policy 3, held-out",
  "job-loop-policy4": "job loop, policy 4",
  "job-loop-policy4-heldout": "job loop, policy 4, held-out",
  "job-loop-models": "job loop, policy 4, two models",
  "job-loop-policy5": "job loop, policy 5",
  "job-loop-policy6": "job loop, policy 6",
  "job-loop-policy7": "job loop, policy 7",
  "job-loop-plain": "job loop, plain search check",
  "case-studies": "case studies",
  "source-roots": "source roots, after screening",
  "old-pytest": "old pytest, after screening",
  "system-compilers": "locked compiler, after screening",
};
const ARM_TEXT = {
  "fixed": "fixed policy",
  "plain": "plain search",
  "model": "with the 1.5B model",
  "1.5b": "with the 1.5B model",
  "1.5b-2": "with the 1.5B model, second run",
  "1.5b-3": "with the 1.5B model, third run",
  "7b": "with the 7B model",
  "1.5b-reads": "with the 1.5B model, reading code",
};
const STATUS_TEXT = {
  reproduced: "reproduced",
  not_confirmed: "not confirmed",
  invalid_run: "invalid run",
  victim_fails_alone: "victim fails alone",
  pair_not_collected: "pair not collected",
  collection_failed: "collection failed",
  build_failed: "build failed",
  unsupported_python: "unsupported Python",
  source_unavailable: "source gone",
  duplicate: "duplicate",
};

let evidence = null;

function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else node.setAttribute(key, value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

function link(href, text) {
  return el("a", { href }, text);
}

function shortRepo(url) {
  return url.replace(/^https:\/\/github\.com\//, "");
}

function repoAt(url, revision) {
  return link(`${url}/tree/${revision}`, `${shortRepo(url)} @ ${revision.slice(0, 7)}`);
}

function handleCode(handle) {
  // A handle may break only after its dots, colons and underscores, never inside a name.
  return el("code", {}, handle.split(/(?<=[.:_])(?![_])/).map((part, i) => (i ? [el("wbr"), part] : part)));
}

function runLine(run) {
  return el("div", { class: "muted small" }, RUN_TEXT[run] || run);
}

function badge(text, kind) {
  return el("span", { class: `badge ${kind}` }, text);
}

function verdictBadge(verdict) {
  const kind = verdict === "mechanism_supported" ? "good" : verdict === "order_witness_only" ? "partial" : "none";
  return badge(VERDICT_TEXT[verdict] || verdict, kind);
}

function table(headers, rows) {
  return el("div", { class: "scroll" },
    el("table", {},
      el("thead", {}, el("tr", {}, headers.map((h) => el("th", { scope: "col" }, h)))),
      el("tbody", {}, rows)));
}

function filterBox(label, onInput) {
  const input = el("input", { type: "search", placeholder: label, "aria-label": label });
  input.addEventListener("input", () => onInput(input.value.trim().toLowerCase()));
  return input;
}

function select(label, options, onChange) {
  const node = el("select", { "aria-label": label },
    el("option", { value: "" }, `All ${label}`),
    options.map(([value, text]) => el("option", { value }, text)));
  node.addEventListener("change", () => onChange(node.value));
  return node;
}

function stat(value, label, href) {
  const body = [el("strong", {}, value), el("span", {}, label)];
  return href ? el("a", { class: "stat", href }, body) : el("div", { class: "stat" }, body);
}

function runsOf(rows) {
  // The runs present, in the order they were made.
  const present = new Set(rows.map((row) => row.run));
  const known = Object.keys(RUN_TEXT).filter((run) => present.has(run));
  const other = [...present].filter((run) => !(run in RUN_TEXT)).sort();
  return [...known, ...other].map((run) => [run, RUN_TEXT[run] || run]);
}

function countBy(rows, key) {
  const counts = {};
  for (const row of rows) counts[row[key]] = (counts[row[key]] || 0) + 1;
  return counts;
}

function overview() {
  const verdicts = evidence.verdicts;
  const supported = verdicts.filter((v) => v.verdict === "mechanism_supported");
  const controls = verdicts.filter((v) => v.role === "control");
  const screened = evidence.screening.filter((s) => s.status !== "duplicate");
  const reproduced = screened.filter((s) => s.status === "reproduced");
  const hosted = evidence.reproductions.filter((r) => r.where === "GitHub-hosted runner");
  const lastHosted = hosted[hosted.length - 1];
  const repositories = new Set(supported.map((v) => v.repository));
  const mechanisms = new Set(supported.map((v) => `${v.repository} ${v.handle}`));
  return [
    el("h1", {}, "Which test changed the state?"),
    el("p", { class: "lede" },
      "OrderWitness replays order-dependent pytest failures in locked-down containers, names the earlier test ",
      "responsible, and tests which shared value made the difference. A separate verifier replays every claim with ",
      "its own seed and signs the verdict. This page lists everything published so far."),
    el("p", { class: "actions" },
      el("a", { class: "button primary", href: "#/verdicts" }, "Browse the signed verdicts"),
      el("a", { class: "button", href: REPO }, "Source and documentation")),
    el("div", { class: "stats" },
      stat(String(mechanisms.size), `mechanisms supported on ${repositories.size} repositories, in ${supported.length} signed verdicts`, "#/verdicts"),
      stat(`${controls.filter((v) => v.verdict === "mechanism_supported").length} of ${controls.length}`, "near-miss controls accepted", "#/verdicts"),
      stat(`${reproduced.length} of ${screened.length}`, "screened repositories reproduced", "#/screening"),
      stat(String(evidence.jobs.length), "jobs run by the job loop", "#/jobs"),
      lastHosted
        ? stat(`${lastHosted.reproduced} of ${lastHosted.bundles}`, `bundles reproduced on a clean runner, ${hosted.length} runs`, "#/reproductions")
        : null),
    el("h2", {}, "How a claim is tested"),
    el("figure", { class: "figure" },
      el("picture", {},
        el("source", { srcset: "arms-dark.svg", media: "(prefers-color-scheme: dark)" }),
        el("img", { src: "arms-light.svg", width: "1280", height: "692",
          alt: "The five arms of a mechanism check, three fresh runs each: the victim alone passes; after the polluter it fails as in CI; with the named value restored it passes; with a placebo restored it still fails; with only that value set from a donor run it fails the same way." })),
      el("figcaption", {}, "The verifier draws the order of the fifteen runs from its own seed. The ",
        link(`${REPO}/blob/main/docs/case-studies/parse_it.md`, "parse_it case study"),
        " follows this claim from the red CI run to the signed verdict.")),
    el("h2", {}, "How to read a verdict"),
    el("dl", { class: "terms" },
      el("dt", {}, verdictBadge("mechanism_supported")),
      el("dd", {}, "The polluter, run right before the victim, broke it 3 of 3 times. Restoring the named value rescued it 3 of 3; a sham restore did not; transferring only that value into a clean victim broke it the same way 3 of 3."),
      el("dt", {}, verdictBadge("order_witness_only")),
      el("dd", {}, "The ordered pair reproduces the failure, but the named value did not pass every control, so the cause is left empty. Every near-miss control is expected to end here.")),
    el("p", { class: "note" },
      "Every incident is a public pair from the iPFlakies dataset, so contamination is graded high. What is measured, ",
      "and what is not yet, is set against the design's acceptance gates in the ",
      link(`${REPO}/blob/main/docs/evaluation.md`, "evaluation page"), "."),
  ];
}

function verdictsView() {
  const rows = evidence.verdicts;
  const body = el("tbody");
  let query = "";
  let run = "";
  function render() {
    const shown = rows.filter((v) => (!run || v.run === run)
      && (!query || [v.repository, v.handle, v.polluter, v.victim, v.name].join(" ").toLowerCase().includes(query)));
    body.replaceChildren(...shown.map((v) => el("tr", {},
      el("td", {}, repoAt(v.repository, v.revision), runLine(v.run)),
      el("td", {}, handleCode(v.handle), el("div", { class: "muted small" }, v.role === "control" ? "near-miss control" : "claim")),
      el("td", {}, verdictBadge(v.verdict)),
      el("td", { class: "arms" }, ARMS.map((arm) => el("span", { class: v.arms[arm] === 3 ? "arm ok" : "arm off", title: `${arm}: ${v.arms[arm]} of 3 as a mechanism needs` }, `${arm} ${v.arms[arm]}/3`))),
      el("td", { class: "num" }, v.seed === null ? "–" : String(v.seed)),
      el("td", {}, link(v.link, "record")))));
    count.textContent = `${shown.length} of ${rows.length} verdicts`;
  }
  const count = el("p", { class: "muted" });
  const view = [
    el("h1", {}, "Signed verdicts"),
    el("p", {}, "Each claim was frozen by the controller, then replayed by the independent verifier: five arms of three ",
      "fresh trials, in a schedule drawn from the seed shown. Each arm counts the trials that gave the outcome a ",
      "supported mechanism needs: a pass when alone and after a restore, the target failure for the pair, the sham ",
      "and the transfer."),
    el("div", { class: "controls" },
      filterBox("Filter by repository, handle or test", (q) => { query = q; render(); }),
      select("runs", runsOf(rows), (r) => { run = r; render(); })),
    count,
    el("div", { class: "scroll" }, el("table", {},
      el("thead", {}, el("tr", {}, ["Repository and run", "Handle", "Verdict", "Arms", "Seed", ""].map((h) => el("th", { scope: "col" }, h)))),
      body)),
  ];
  render();
  return view;
}

function jobsView() {
  const rows = evidence.jobs;
  const body = el("tbody");
  let run = "";
  let query = "";
  function render() {
    const shown = rows.filter((j) => (!run || j.run === run) && (!query || [j.incident, j.handle || ""].join(" ").toLowerCase().includes(query)));
    body.replaceChildren(...shown.map((j) => el("tr", {},
      el("td", {}, j.incident, runLine(j.run)),
      el("td", {}, ARM_TEXT[j.arm] || j.arm),
      el("td", {}, j.claim === null ? el("span", { class: "muted" }, `closed: ${j.stop || j.end}`)
        : [j.claim === "mechanism" ? "mechanism" : "order witness", j.handle ? [" on ", handleCode(j.handle)] : null]),
      el("td", {}, j.signed ? verdictBadge(j.signed) : el("span", { class: "muted" }, "–")),
      el("td", { class: "num" }, String(j.replays)),
      el("td", { class: "num" }, String(j.decisions)),
      el("td", { class: "num" }, `${j.wall_s} s`),
      el("td", {}, link(j.link, "report")))));
    count.textContent = `${shown.length} of ${rows.length} jobs`;
  }
  const count = el("p", { class: "muted" });
  const view = [
    el("h1", {}, "Jobs"),
    el("p", {}, "Each row is one ", el("code", {}, "ow investigate"), " job: one incident, run as one ledger job that pays ",
      "for every replay and model decision. A mechanism claim counts only once the verifier signs it as supported. A ",
      "claim the verifier had already judged, on the same incident and handle, was not signed again when another arm ",
      "or run made it."),
    el("div", { class: "controls" },
      filterBox("Filter by incident or handle", (q) => { query = q; render(); }),
      select("runs", runsOf(rows), (r) => { run = r; render(); })),
    count,
    el("div", { class: "scroll" }, el("table", {},
      el("thead", {}, el("tr", {}, ["Incident and run", "Arm", "Claim", "Verifier", "Replays", "Decisions", "Time", ""].map((h) => el("th", { scope: "col" }, h)))),
      body)),
  ];
  render();
  return view;
}

function screeningView() {
  const rows = evidence.screening;
  const counts = countBy(rows, "status");
  const order = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  const body = el("tbody");
  let status = "";
  let query = "";
  function render() {
    const shown = rows.filter((s) => (!status || s.status === status)
      && (!query || [s.repository, s.reason].join(" ").toLowerCase().includes(query)));
    body.replaceChildren(...shown.map((s) => el("tr", {},
      el("td", { class: "num" }, String(s.position)),
      el("td", {}, repoAt(s.repository, s.revision)),
      el("td", {}, badge(STATUS_TEXT[s.status] || s.status, s.status === "reproduced" ? "good" : "none")),
      el("td", { class: "small" }, s.reason))));
    count.textContent = `${shown.length} of ${rows.length} positions`;
  }
  const count = el("p", { class: "muted" });
  const view = [
    el("h1", {}, "Screening"),
    el("p", {}, "Repositories from the iPFlakies dataset, in a pre-registered, seeded order, each screened in turn with ",
      "none skipped. A repository counts as reproduced when its recorded victim passes alone and fails after its ",
      "recorded polluter in fresh containers."),
    el("div", { class: "stats" }, order.map(([name, n]) => stat(String(n), STATUS_TEXT[name] || name))),
    el("div", { class: "controls" },
      filterBox("Filter by repository or reason", (q) => { query = q; render(); }),
      select("outcomes", order.map(([name]) => [name, STATUS_TEXT[name] || name]), (value) => { status = value; render(); })),
    count,
    el("div", { class: "scroll" }, el("table", {},
      el("thead", {}, el("tr", {}, ["#", "Repository", "Outcome", "Reason"].map((h) => el("th", { scope: "col" }, h)))),
      body)),
  ];
  render();
  return view;
}

function reproductionsView() {
  return [
    el("h1", {}, "Reproductions"),
    el("p", {}, el("code", {}, "make reproduce"), " downloads and verifies every upstream source, rebuilds the guest ",
      "images and replays every published bundle with the published verifier key pinned. On a GitHub-hosted runner, ",
      "it is a machine that never saw the development work. The newest run is first."),
    table(["Record", "Where", "Bundles reproduced", "Commit", ""], evidence.reproductions.slice().reverse().map((r) => el("tr", {},
      el("td", {}, r.record),
      el("td", {}, r.where),
      el("td", {}, badge(`${r.reproduced} of ${r.bundles}`, r.reproduced === r.bundles ? "good" : "partial")),
      el("td", {}, r.commit ? link(`${REPO}/commit/${r.commit}`, el("code", {}, r.commit.slice(0, 7))) : "–"),
      el("td", {}, r.run ? link(r.run, "run") : null, r.run ? " · " : null, link(r.link, "record"))))),
  ];
}

const ROUTES = {
  "": overview,
  "verdicts": verdictsView,
  "jobs": jobsView,
  "screening": screeningView,
  "reproductions": reproductionsView,
};

function route() {
  const name = location.hash.replace(/^#\/?/, "");
  const render = ROUTES[name] || overview;
  document.getElementById("view").replaceChildren(...render().filter(Boolean));
  for (const a of document.querySelectorAll("nav a")) {
    a.toggleAttribute("aria-current", a.getAttribute("href") === `#/${name}`);
  }
  document.getElementById("main").focus({ preventScroll: true });
}

async function start() {
  const status = document.getElementById("status");
  try {
    const response = await fetch("data/evidence.json", { cache: "no-cache" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    evidence = await response.json();
  } catch (error) {
    status.textContent = `The evidence could not be loaded (${error.message}).`;
    return;
  }
  status.remove();
  if (evidence.commit) {
    document.getElementById("built").replaceChildren("Results from commit ",
      link(`${REPO}/commit/${evidence.commit}`, el("code", {}, evidence.commit.slice(0, 7))), ".");
  }
  window.addEventListener("hashchange", route);
  route();
}

start();
