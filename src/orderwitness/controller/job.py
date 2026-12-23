"""One investigation as a ledger run: the blueprint's bounded loop (§11, §16).

A job is admitted (or found again) in the ledger, then:

1. **References.** The fixed policy runs the victim alone and the captured order, each once
   more if it disagrees; two disagreements close the run as inconclusive.
2. **Search.** The policy narrows the captured order to one polluter as ranked search
   does: the static reading's suspect tiers first, then order-preserving narrowing, one pair
   probe per subset, keeping a replay in reserve for the observing replay and for each
   issued state handle. Several tests that fail only together end the search as an
   interaction.
3. **State.** On the witnessed pair, the policy first replays it once more while the
   recorder observes which of the project's attributes changed before the victim; if the
   victim still failed as the target, each changed attribute is issued as a state handle the
   polluter writes, after its environment keys (ADR 0020). The policy then restores the one
   handle the polluter writes, or, with no model, each it writes until one rescues the
   victim, and submits that mechanism. A key the victim names comes first, then the keys that
   share most words with the victim's node ID, then issue order. When it writes several and
   the job has a model, each decision is asked of the model instead, with the context pack
   and a schema holding it to restores of that pair on handles the polluter writes and no
   restore has tried, and to claims on handles it writes; it is paid for in the ledger,
   checked by the registry and dispatched. Two decisions in a row with no new observation
   end it.
4. **End.** An accepted submission is frozen and the run waits for the independent
   verifier. Without one, the witnessed pair is frozen as an order witness; without a pair,
   the run closes as inconclusive, or unsupported. A run with a cancellation request
   reserves nothing more, so the job stops before its next paid step, freezes nothing and
   closes the run as cancelled (ADR 0027).

Every step is derived from the incident, the static reading and the receipts committed in
the ledger, so running a job again replays everything it paid for, at no cost, and goes on
from where it stopped. A finished run replays with no lease at all: nothing can be spent.
A replay asked for as such never takes a lease either, so it needs neither a runner that
works nor a model, and it stops where the record ends.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from orderwitness.context.index import INDEX_VERSION, CodeIndex, build_index
from orderwitness.context.rank import RankedTest
from orderwitness.context.writes import WriteKind
from orderwitness.controller import policy
from orderwitness.controller.pack import (
    SOURCE_TOKENS,
    JobFacts,
    StateOption,
    Suspect,
    pack,
    report,
)
from orderwitness.controller.rules import (
    INCONSISTENT_LIMIT,
    NoProgress,
    holds,
    restored,
    timed_out,
    witnessed_pair,
)
from orderwitness.controller.steps import OUTAGE, Actor, Step, action_key
from orderwitness.controller.submit import Nomination, Submission, SubmissionDesk
from orderwitness.ledger.budget import DEFAULT_BUDGET, Budget, Charge
from orderwitness.ledger.decisions import DecisionOutcome, DecisionStore, MeteredDecisions
from orderwitness.ledger.durable import DurableStore, RecordEndedError
from orderwitness.ledger.errors import (
    BudgetExceededError,
    CancelledError,
    DeadlineExceededError,
    LedgerError,
    LedgerIntegrityError,
    UnknownRunError,
)
from orderwitness.ledger.metered import TENANT, InterveningRunner, MeteredRunner, ReceiptStore
from orderwitness.ledger.reads import MeteredReads
from orderwitness.ledger.records import (
    Admission,
    Lease,
    RunPhase,
    RunState,
    canonical_json,
    digest,
    semantic_job_key,
)
from orderwitness.ledger.resume import Binding, any_receipt, resume
from orderwitness.ledger.store import Ledger
from orderwitness.models.base import StrictModel
from orderwitness.models.enums import ProbeResult, Verdict
from orderwitness.models.handle import StateHandle, is_placebo
from orderwitness.models.incident import IncidentManifest
from orderwitness.probe.narrow import narrow
from orderwitness.probe.search import Strategy, suspect_sets
from orderwitness.prompts import (
    ANSWER_SYSTEM,
    ANSWER_TASK,
    LOOP_SYSTEM,
    LOOP_TASK,
    READING_SYSTEM,
    READING_TASK,
    SYSTEM,
    TASK,
    Prompt,
    load,
)
from orderwitness.providers.base import Provider
from orderwitness.telemetry.spans import Value, span
from orderwitness.tools.actions import (
    MAX_ORDER,
    Decision,
    ProbeDecision,
    ProbeRecipe,
    StopDecision,
    StopReason,
    SubmitDecision,
    Tool,
)
from orderwitness.tools.broker import Broker
from orderwitness.tools.code import CodeTools
from orderwitness.tools.grammar import job_schema
from orderwitness.tools.handles import HandleTable
from orderwitness.tools.observe import Observed
from orderwitness.tools.registry import Refusal, Registry, ToolResult

WORKER = "ow-investigate"
LEASE_TTL_MS = 300_000
"""Longer than one model call may take, so a live worker never loses its lease mid-call."""
OUTPUT_TOKENS = 512
"""A decision's output cap: a decision is a few dozen tokens, and an order of 128 tests fits."""
TOOLS = frozenset({Tool.PROBE, Tool.EVIDENCE, Tool.SUBMIT})
"""The actions a job offers a model."""
CODE_TOOLS = frozenset({Tool.LOCATE, Tool.READ})
"""What a reading model is offered besides (ADR 0030)."""
LOCATED = 8
"""The most results a reading model's locate may ask for."""
READ_LINES = 50
"""The most lines a reading model's read may ask for."""
MAX_STATES = 8
POLICY_VERSION = 6
"""1: one clear suspect, then the model. 2: ranked narrowing, then restores on the pair.
3: as 2, with names spelled PASS or PWD refused and the polluter's keys restored in
:func:`policy.restore_order`. 4: as 3, with the attributes an observing replay of the pair
saw change issued as handles too (ADR 0020). 5: as 4, with replay times left out of what a
model is shown, and only the handles the witnessed polluter writes offered to it (ADR 0022).
6: as 5, with a mechanism claim offered only for a handle whose restore rescued the victim
(ADR 0024)."""
READING_POLICY_VERSION = 7
"""7: as 6, with locate and read offered to the model while it chooses restores, only when the
job asks for it (ADR 0030); a job that does not is still policy 6."""
OBSERVING_REPLAYS = 1
"""Kept in reserve during the search for the observing replay of the witnessed pair."""
ANSWERED_AGAIN = frozenset({Tool.PROBE, Tool.EVIDENCE, Tool.LOCATE, Tool.READ})
"""Actions a repeat of which is answered from its earlier step, without paying again."""
LIVE = frozenset({RunPhase.QUEUED, RunPhase.PREPARING, RunPhase.EXPLORING, RunPhase.INCONCLUSIVE})


class TreeChangedError(ValueError):
    """The tree a reading job indexed is not the tree the job is bound to."""


class JobUnfinishedError(LedgerError):
    """A replay reached the end of the record of a job that has not finished."""

    code = "UNFINISHED"


class ModelRole(StrEnum):
    """What a job's model decides. The first is the product's; ADR 0025 compares the others."""

    HANDLES = "handles"
    """Which of the polluter's state handles to restore, once the fixed policy found the pair."""
    REPLAYS = "replays"
    """Every replay after the references, from the same tools: the general agent."""
    ANSWER = "answer"
    """The whole claim, once, from the first context: the one-shot model."""


PROMPTS = {
    ModelRole.HANDLES: (SYSTEM, TASK),
    ModelRole.REPLAYS: (LOOP_SYSTEM, LOOP_TASK),
    ModelRole.ANSWER: (ANSWER_SYSTEM, ANSWER_TASK),
}


class JobEnd(StrEnum):
    SUBMITTED = "submitted"
    """A claim was frozen; the run waits for the independent verifier."""
    NOMINATED = "nominated"
    """The model named a claim that nothing in the job tested; the verifier decides alone."""
    CLOSED = "closed"
    """No claim: the run closed as inconclusive or unsupported."""


class LoopStop(StrEnum):
    """Why the loop itself stopped, for a reason a model is never offered as its own."""

    TIMED_OUT = "timed_out"
    """The references did not hold, and each replay that failed to hold one hit its time limit.
    It showed nothing, so nothing says whether the failure reproduces."""
    NO_ANSWER = "no_answer"
    """A model with one answer gave none that the job could read, and gets no second."""
    CANCELLED = "cancelled"
    """The run has a cancellation request (ADR 0027): it reserved nothing more, froze nothing,
    and closed as cancelled."""


class SubmissionStore(DurableStore[Submission]):
    """The claim each run froze, one file per run, written before the run moves on."""

    def __init__(self, directory: Path) -> None:
        super().__init__(directory, Submission)


@dataclass(frozen=True)
class JobStores:
    receipts: ReceiptStore
    decisions: DecisionStore
    submissions: SubmissionStore

    @classmethod
    def beside(cls, ledger: Path) -> JobStores:
        """The stores of the ledger at ``ledger``, in directories named after it."""
        return cls(
            receipts=ReceiptStore(Path(f"{ledger}.receipts")),
            decisions=DecisionStore(Path(f"{ledger}.decisions")),
            submissions=SubmissionStore(Path(f"{ledger}.submissions")),
        )


class JobReport(StrictModel):
    """What one pass over a job did, and where the run stands."""

    run_id: str
    resumed: bool
    policy_hash: str
    model_id: str | None
    end: JobEnd
    references_held: bool
    submission: Submission | None
    nomination: Nomination | None = None
    """A one-shot model's untested claim; a job never has both."""
    decided_by: Actor | None
    """Who made the accepted submission or the nomination: the fixed policy or the model."""
    stop: StopReason | LoopStop | None
    verdict: Verdict | None
    steps: tuple[str, ...]
    decisions_paid: int
    decisions_reused: int
    probes_paid: int
    probes_reused: int
    spent: Charge
    limits: Charge


def job_policy(
    model_id: str | None,
    budget: Budget,
    system: Prompt,
    task: Prompt,
    strategy: Strategy = Strategy.RANKED,
    role: ModelRole = ModelRole.HANDLES,
    *,
    reads_code: bool = False,
) -> str:
    """Everything that decides a job's choices; changing any part makes a new job.

    The strategy, the model's role and reading code are written only when they are not the
    default, so the digest of every policy recorded before there was a choice still names the
    same policy.
    """
    described: dict[str, object] = {
        "tool": "investigate",
        "version": POLICY_VERSION,
        "model": model_id,
        "prompts": {system.name: system.sha256, task.name: task.sha256},
        "tools": sorted(TOOLS),
        "output_tokens": OUTPUT_TOKENS,
        "budget": budget.model_dump(mode="json"),
    }
    if strategy is not Strategy.RANKED:
        described["strategy"] = strategy.value
    if role is not ModelRole.HANDLES:
        described["model_decides"] = role.value
    if reads_code:
        described["version"] = READING_POLICY_VERSION
        described["tools"] = sorted(TOOLS | CODE_TOOLS)
        described["code"] = {
            "index": INDEX_VERSION,
            "located": LOCATED,
            "read_lines": READ_LINES,
            "source_tokens": SOURCE_TOKENS,
        }
    return digest(canonical_json(described))


@dataclass(frozen=True)
class JobIdentity:
    """What names a job: its task, its policy, and the key the ledger admits its run by."""

    task_hash: str
    policy_hash: str
    job_key: str


def job_identity(
    manifest: IncidentManifest,
    *,
    source_tree: str,
    image: str,
    model_id: str | None = None,
    budget: Budget = DEFAULT_BUDGET,
    strategy: Strategy = Strategy.RANKED,
    role: ModelRole = ModelRole.HANDLES,
    reads_code: bool = False,
) -> JobIdentity:
    """The job ``investigate`` runs for this incident, tree, image and policy.

    The defaults are the fixed policy's, which ``ow investigate`` uses when no model is named.
    """
    system, task = _prompts(role, reads_code)
    policy_hash = job_policy(model_id, budget, system, task, strategy, role, reads_code=reads_code)
    task_hash = digest(
        canonical_json(
            {"incident": manifest.model_dump(mode="json"), "tree": source_tree, "image": image}
        )
    )
    job_key = semantic_job_key(
        repository=manifest.repository,
        sha=manifest.revision,
        incident_digest=task_hash,
        policy=policy_hash,
    )
    return JobIdentity(task_hash=task_hash, policy_hash=policy_hash, job_key=job_key)


def ended_run(ledger: Ledger, identity: JobIdentity) -> RunState | None:
    """The job's run, if it has ended: past exploring, so running the job again only replays it.

    A run still queued, preparing, exploring or inconclusive is not ended: a job cut short there
    resumes from its ledger.
    """
    return next(
        (r for r in ledger.runs() if r.job_key == identity.job_key and r.phase not in LIVE), None
    )


def _prompts(role: ModelRole, reads_code: bool) -> tuple[Prompt, Prompt]:
    names = (READING_SYSTEM, READING_TASK) if reads_code else PROMPTS[role]
    system, task = (load(name) for name in names)
    return system, task


def issue(
    job: str,
    manifest: IncidentManifest,
    ranking: Sequence[RankedTest],
    budget: Budget,
    strategy: Strategy = Strategy.RANKED,
) -> tuple[HandleTable, JobFacts]:
    """The job's handles and facts, issued in a fixed order from the incident and the reading.

    Tests get their captured positions, the victim last. State handles are the literal
    environment keys the suspects write, the strongest suspect's first; names that look
    like credentials and the sham's placebo are never issued.

    For a plain search, the same keys are issued in order of name, and nothing says which
    test writes which: that is what the static reading would have told it (ADR 0025).
    """
    predecessors = list(manifest.predecessors)
    if [test.nodeid for test in ranking] != predecessors:
        raise ValueError("the ranking must cover the victim's predecessors, in captured order")
    handles = HandleTable(job)
    for nodeid in manifest.order:
        handles.test(nodeid)
    suspects = sorted(
        (
            Suspect(test=index, score=test.score, reasons=test.reasons)
            for index, test in enumerate(ranking)
            if test.score > 0
        ),
        key=lambda suspect: (-suspect.score, suspect.test),
    )
    writers: dict[StateHandle, list[int]] = {}
    for suspect in suspects:
        for write in ranking[suspect.test].writes:
            if write.kind is not WriteKind.ENV_KEY or write.target is None:
                continue
            try:
                handle = StateHandle(kind="env", name=write.target)
            except ValidationError:
                continue
            if is_placebo(handle):
                continue
            tests = writers.setdefault(handle, [])
            if suspect.test not in tests:
                tests.append(suspect.test)
    if strategy is Strategy.DDMIN:
        suspects = []
        writers = {handle: [] for handle in sorted(writers, key=lambda handle: handle.name)}
    states = tuple(
        StateOption(id=handles.state(handle), handle=handle, writers=tuple(tests))
        for handle, tests in itertools.islice(writers.items(), MAX_STATES)
    )
    facts = JobFacts(
        victim=handles.test(manifest.victim),
        predecessors=len(predecessors),
        failure_phase=manifest.signature.phase,
        exception_type=manifest.signature.exception_type,
        suspects=tuple(suspects),
        states=states,
        decisions=max(1, budget.limits.decisions),
        executions=max(1, budget.limits.executions),
    )
    return handles, facts


def investigate(
    ledger: Ledger,
    stores: JobStores,
    runner: InterveningRunner,
    manifest: IncidentManifest,
    project: Path,
    *,
    source_tree: str,
    image: str,
    ranking: Sequence[RankedTest],
    named: frozenset[str] = frozenset(),
    provider: Provider | None = None,
    budget: Budget = DEFAULT_BUDGET,
    strategy: Strategy = Strategy.RANKED,
    role: ModelRole = ModelRole.HANDLES,
    reads_code: bool = False,
    replay: bool = False,
) -> JobReport:
    """Run the job for this incident, tree, image and policy, or resume or replay it.

    ``ranking`` and ``named`` are the static reading of this tree: the predecessors scored,
    and the string literals the victim's code names. Without a provider, only the fixed
    policy decides. The ``ddmin`` strategy is the comparison's plain arm (ADR 0025): it
    narrows without suspects, then restores every handle of the job in order of name, and
    it takes no model. ``role`` is what the model decides. A job is the incident on this
    source tree and image under this policy, which names the model and its role: a different
    model is a different job, as the blueprint requires. With ``reads_code``, the model may also
    locate and read the tree's code while it chooses restores (policy 7, ADR 0030); the tree is
    indexed first, and must still be the one named. With ``replay``, the job must already be in
    the ledger, and is shown from its record without spending anything.
    """
    if provider is not None and strategy is not Strategy.RANKED:
        raise ValueError("a model chooses only among the handles a ranked search attributes")
    if provider is None and role is not ModelRole.HANDLES:
        raise ValueError("a job without a model has nothing for one to decide")
    if reads_code and (provider is None or role is not ModelRole.HANDLES):
        raise ValueError("only a model choosing the polluter's handles reads code")
    index: CodeIndex | None = None
    if reads_code:
        index = build_index(project)
        if index.tree != source_tree:
            raise TreeChangedError(
                f"the tree indexed is {index.tree[:12]}, not the job's {source_tree[:12]}"
            )
    system, task = _prompts(role, reads_code)
    model_id = None if provider is None else provider.model_id
    identity = job_identity(
        manifest,
        source_tree=source_tree,
        image=image,
        model_id=model_id,
        budget=budget,
        strategy=strategy,
        role=role,
        reads_code=reads_code,
    )
    task_hash, policy_hash, job_key = identity.task_hash, identity.policy_hash, identity.job_key
    described: dict[str, Value] = {
        "ow.job_key": job_key,
        "ow.task_hash": task_hash,
        "ow.policy_hash": policy_hash,
        "ow.policy_version": READING_POLICY_VERSION if reads_code else POLICY_VERSION,
        "ow.model_id": model_id or "none",
        "ow.system_prompt_sha256": system.sha256,
        "ow.task_prompt_sha256": task.sha256,
        "ow.image": image,
        "ow.tree_sha256": source_tree,
        "ow.strategy": strategy.value,
        "ow.role": role.value,
        "ow.reads_code": reads_code,
        "ow.replay": replay,
    }
    with span("ow.job", described) as traced:
        if replay:
            run = next((r for r in ledger.runs() if r.job_key == job_key), None)
            if run is None:
                raise UnknownRunError("this ledger holds no such job to replay")
            lease = None
        else:
            run = ledger.admit(
                Admission(
                    tenant=TENANT,
                    job_key=job_key,
                    task_hash=task_hash,
                    source_sha=source_tree,
                    image=image,
                    policy_hash=policy_hash,
                    budget=budget,
                )
            )
            binding = Binding(source_sha=source_tree, image=image, policy_hash=policy_hash)
            lease = _take(ledger, run, stores, binding)
        traced.set_attribute("ow.run_id", run.run_id)
        job = Investigation(
            ledger,
            stores,
            runner,
            manifest,
            project,
            ranking,
            provider,
            named=named,
            run_id=run.run_id,
            lease=lease,
            budget=budget,
            strategy=strategy,
            role=role,
            prompts=(system, task),
            index=index,
        )
        job.explore()
        finished = job.finish(resumed=run.phase is not RunPhase.QUEUED, policy_hash=policy_hash)
        traced.set_attribute("ow.resumed", finished.resumed)
        traced.set_attribute("ow.end", finished.end.value)
        traced.set_attribute("ow.steps", len(finished.steps))
        if finished.stop is not None:
            traced.set_attribute("ow.stop", finished.stop.value)
        if finished.submission is not None:
            traced.set_attribute("ow.claim_level", finished.submission.claim_level.value)
        return finished


def _take(ledger: Ledger, run: RunState, stores: JobStores, binding: Binding) -> Lease | None:
    """The lease to work under, or None when the run is past exploring and may only replay."""
    if run.phase is RunPhase.QUEUED:
        lease = ledger.claim(run.run_id, WORKER, ttl_ms=LEASE_TTL_MS)
        ledger.advance(lease, RunPhase.PREPARING)
    elif run.phase in LIVE:
        lease = resume(
            ledger,
            run.run_id,
            worker=WORKER,
            binding=binding,
            find_receipt=any_receipt(stores.receipts.find, stores.decisions.find),
            ttl_ms=LEASE_TTL_MS,
        ).lease
    else:
        return None
    if ledger.run(run.run_id).phase is RunPhase.PREPARING:
        ledger.advance(lease, RunPhase.EXPLORING)
    return lease


class Investigation:
    """One pass over a job: its handles, its registry and its transcript."""

    def __init__(
        self,
        ledger: Ledger,
        stores: JobStores,
        runner: InterveningRunner,
        manifest: IncidentManifest,
        project: Path,
        ranking: Sequence[RankedTest],
        provider: Provider | None,
        *,
        named: frozenset[str],
        run_id: str,
        lease: Lease | None,
        budget: Budget,
        strategy: Strategy,
        role: ModelRole,
        prompts: tuple[Prompt, Prompt],
        index: CodeIndex | None = None,
    ) -> None:
        self.ledger = ledger
        self.stores = stores
        self.ranking = tuple(ranking)
        self.named = named
        self.strategy = strategy
        self.role = role
        self.victim_node = manifest.victim
        self.provider = provider
        self.run_id = run_id
        self.lease = lease
        self.system, self.task = prompts
        self.handles, self.facts = issue(run_id, manifest, ranking, budget, strategy)
        self.victim = self.facts.victim
        self.runner = MeteredRunner(
            runner, ledger, stores.receipts, run_id=run_id, lease=lease, ttl_ms=LEASE_TTL_MS
        )
        reads = MeteredReads(ledger, run_id=run_id, lease=lease, ttl_ms=LEASE_TTL_MS)
        self.broker = Broker(self.runner, reads, project, manifest.signature)
        self.desk = SubmissionDesk(run_id, self.victim, self.broker.observed)
        self.registry = Registry()
        self.broker.register(self.registry)
        self.registry.register(Tool.SUBMIT, self.desk.submit)
        self.reads_code = index is not None
        if index is not None:
            CodeTools(index, project, reads).register(self.registry)
        self.decisions = (
            None
            if provider is None
            else MeteredDecisions(
                provider,
                ledger,
                stores.decisions,
                run_id=run_id,
                lease=lease,
                ttl_ms=LEASE_TTL_MS,
                max_output_tokens=OUTPUT_TOKENS,
            )
        )
        self.steps: list[Step] = []
        self.nominated: Nomination | None = None
        self.references_held = False
        self.stop: StopReason | LoopStop | None = None
        self._latest: dict[str, Step] = {}

    # Steps --------------------------------------------------------------------

    def act(self, actor: Actor, decision: Decision, *, fresh: bool = False) -> Step:
        """Dispatch a typed decision, or answer a repeated probe or read from its last step."""
        described: dict[str, Value] = {
            "ow.step": len(self.steps) + 1,
            "ow.actor": actor.value,
            "ow.action": decision.action,
        }
        with span("ow.tool", described) as traced:
            step = self._act(actor, decision, fresh=fresh)
            traced.set_attribute("ow.dispatched", step.result.dispatched)
            if step.result.code is not None:
                traced.set_attribute("ow.code", step.result.code)
            if step.repeat_of is not None:
                traced.set_attribute("ow.repeat_of", step.repeat_of)
            return step

    def _act(self, actor: Actor, decision: Decision, *, fresh: bool) -> Step:
        if (
            actor is Actor.MODEL
            and isinstance(decision, ProbeDecision)
            and decision.args.recipe is ProbeRecipe.OBSERVE
        ):
            refused = ToolResult(
                tool=Tool.PROBE,
                dispatched=False,
                code=Refusal.BAD_ARGS,
                message="only the fixed policy observes attributes",
            )
            return self._append(actor, decision, refused)
        key = action_key(decision)
        earlier = None if fresh else self._latest.get(key)
        if earlier is not None:
            return self._append(
                actor,
                decision,
                earlier.result,
                repeat_of=earlier.number,
                observed=earlier.observed,
            )
        self.broker.last = None
        result = self.registry.dispatch(decision, self.handles)
        step = self._append(
            actor,
            decision,
            result,
            observed=self.broker.last if result.tool is Tool.PROBE else None,
        )
        if result.dispatched and decision.action in ANSWERED_AGAIN:
            self._latest[key] = step
        return step

    def _append(
        self,
        actor: Actor,
        decision: Decision | None,
        result: ToolResult,
        *,
        repeat_of: int | None = None,
        observed: Observed | None = None,
    ) -> Step:
        step = Step(
            number=len(self.steps) + 1,
            actor=actor,
            decision=decision,
            result=result,
            repeat_of=repeat_of,
            observed=observed,
        )
        self.steps.append(step)
        return step

    # The loop -----------------------------------------------------------------

    def explore(self) -> None:
        try:
            self.references_held = self._references()
            if not self.references_held:
                return
            if self.role is ModelRole.ANSWER:
                self._ask_once()
                return
            if self.role is ModelRole.REPLAYS:
                self._let_the_model_loop()
                return
            polluter = self._search()
            if polluter is not None:
                self._explain(polluter)
        except (BudgetExceededError, DeadlineExceededError):
            self.stop = StopReason.BUDGET
        except CancelledError:
            self.stop = LoopStop.CANCELLED
        except RecordEndedError:
            # A replay of a cancelled run ends where the request took effect, and only there.
            if self.lease is not None or self._recorded() is not Verdict.CANCELLED:
                raise
            self.stop = LoopStop.CANCELLED

    def _references(self) -> bool:
        if self.facts.predecessors > MAX_ORDER:
            self.stop = StopReason.UNSUPPORTED
            return False
        inconsistent: list[Step] = []
        references = (
            (ProbeResult.PASS, policy.alone(self.victim)),
            (ProbeResult.TARGET_FAIL, policy.captured(self.facts.predecessors, self.victim)),
        )
        for expected, decision in references:
            while not holds(step := self.act(Actor.POLICY, decision, fresh=True), expected):
                inconsistent.append(step)
                if len(inconsistent) >= INCONSISTENT_LIMIT:
                    late = all(timed_out(step) for step in inconsistent)
                    self.stop = LoopStop.TIMED_OUT if late else StopReason.NOT_REPRODUCIBLE
                    return False
        return True

    def _fails_after(self, tests: tuple[int, ...]) -> bool:
        """One narrowing step: these earlier tests, then the victim, failing as the target."""
        return holds(
            self.act(Actor.POLICY, policy.subset(tests, self.victim)), ProbeResult.TARGET_FAIL
        )

    def _search(self) -> int | None:
        """The polluter, narrowed from the captured order as ``ow search`` narrows it."""
        nodeids = tuple(test.nodeid for test in self.ranking)
        position = {nodeid: index for index, nodeid in enumerate(nodeids)}
        space = tuple(range(self.facts.predecessors))
        known: dict[tuple[int, ...], bool] = {}
        tiers = suspect_sets(nodeids, self.ranking) if self.strategy is Strategy.RANKED else []
        for _, suspects in tiers:
            tests = tuple(position[nodeid] for nodeid in suspects)
            known[tests] = self._fails_after(tests)
            if known[tests]:
                space = tests
                break
        replays = sum(step.replayed for step in self.steps)
        spare = self.facts.executions - replays - len(self.facts.states) - OBSERVING_REPLAYS
        narrowing = narrow(space, self._fails_after, budget=max(0, spare), known=known)
        if len(narrowing.minimal) != 1:
            self.stop = StopReason.BUDGET if narrowing.exhausted else StopReason.INTERACTION
            return None
        polluter = narrowing.minimal[0]
        if witnessed_pair(self.steps, self.victim, polluter) is None:
            self.stop = StopReason.INSEPARABLE
            return None
        return polluter

    def _observe(self, polluter: int) -> None:
        """Replay the pair while observing, and add what it saw change to the polluter's handles.

        The broker issues the handles only when the observed replay failed as the target
        did; they come after the environment keys, written by the polluter alone.
        """
        step = self.act(Actor.POLICY, policy.observe(polluter, self.victim))
        if not holds(step, ProbeResult.TARGET_FAIL) or step.observed is None:
            return
        known = {option.id for option in self.facts.states}
        added = tuple(
            StateOption(id=handle, handle=self.handles.state_of(handle), writers=(polluter,))
            for handle in step.observed.changed or ()
            if handle not in known
        )
        if added:
            self.facts = self.facts.model_copy(update={"states": (*self.facts.states, *added)})

    def _explain(self, polluter: int) -> None:
        """Find which handle the polluter writes explains the failure, or leave the pair."""
        self._observe(polluter)
        written = [option for option in self.facts.states if polluter in option.writers]
        if len(written) > 1 and self.decisions is not None:
            self._ask_the_model(polluter)
            return
        ordered = (
            policy.restore_order(written, self.victim_node, self.named)
            if self.strategy is Strategy.RANKED
            else self.facts.states
        )
        for handle in (option.id for option in ordered):
            rescued = self.act(Actor.POLICY, policy.restore(polluter, self.victim, handle))
            if (
                holds(rescued, ProbeResult.PASS)
                and rescued.observed is not None
                and rescued.observed.restore_changed is True
            ):
                found = witnessed_pair(self.steps, self.victim, polluter)
                assert found is not None  # noqa: S101 - _search returned a witnessed polluter
                evidence = [found[1], rescued.observed.event]
                self.act(Actor.POLICY, policy.mechanism(polluter, self.victim, handle, evidence))
                return
        self.stop = StopReason.INSEPARABLE

    def _ask_the_model(self, polluter: int) -> None:
        stalled = NoProgress()
        written = [option.id for option in self.facts.states if polluter in option.writers]
        while self.desk.accepted is None:
            tried = restored(self.steps, polluter)
            schema = job_schema(
                self.handles,
                self.victim,
                TOOLS | CODE_TOOLS if self.reads_code else TOOLS,
                recipes={ProbeRecipe.RESTORE},
                polluter=polluter,
                restorable=[handle for handle in written if handle not in tried],
                claimable=self.desk.rescued(polluter),
                explained=True,
                located=LOCATED if self.reads_code else None,
                read_lines=READ_LINES if self.reads_code else None,
            )
            if not self._model_goes_on(schema, stalled):
                return

    def _let_the_model_loop(self) -> None:
        """The general agent: the model chooses every replay, and how to narrow the order.

        The first pair it witnesses is replayed once more to see which attributes changed, as
        the fixed policy does, because no model may ask for that (ADR 0020). It is offered only
        what can lead to a claim the desk accepts: no pair probe of the whole order, which the
        references ran, and no restore or claim before a pair is witnessed, since every claim
        rests on one.
        """
        stalled = NoProgress()
        polluter: int | None = None
        while self.desk.accepted is None:
            found = witnessed_pair(self.steps, self.victim)
            if polluter is None and found is not None:
                polluter = found[0]
                self._observe(polluter)
            tried = {} if polluter is None else restored(self.steps, polluter)
            schema = job_schema(
                self.handles,
                self.victim,
                TOOLS if polluter is not None else TOOLS - {Tool.SUBMIT},
                recipes={ProbeRecipe.PAIR, *([] if polluter is None else [ProbeRecipe.RESTORE])},
                restorable=[option.id for option in self.facts.states if option.id not in tried],
                claimable=set() if polluter is None else self.desk.rescued(polluter),
                part_only=True,
                explained=True,
            )
            if not self._model_goes_on(schema, stalled):
                return

    def _model_goes_on(self, schema: dict[str, Any], stalled: NoProgress) -> bool:
        """Take one decision and its step; False once the model stopped or learns nothing more."""
        decision = self._decide(schema)
        if isinstance(decision, StopDecision):
            self._stopped(decision)
            return False
        if isinstance(decision, ToolResult):
            step = self._append(Actor.MODEL, None, decision)
        else:
            step = self.act(Actor.MODEL, decision)
        if self.desk.accepted is None and stalled.record(step):
            self.stop = StopReason.NO_PROGRESS
            return False
        return True

    def _ask_once(self) -> None:
        """The one-shot model: one claim from the first context, which no probe here tests."""
        schema = job_schema(self.handles, self.victim, {Tool.SUBMIT}, explained=True)
        decision = self._decide(schema)
        if isinstance(decision, StopDecision):
            self._stopped(decision)
            return
        if isinstance(decision, SubmitDecision) and decision.args.victim == self.victim:
            args = decision.args
            self.nominated = Nomination(
                schema_version=1,
                run_id=self.run_id,
                claim_level=args.claim_level,
                polluter=self.handles.node(args.polluter),
                victim=self.victim_node,
                handle=None if args.handle is None else self.handles.state_of(args.handle),
            )
            result = ToolResult(tool=Tool.SUBMIT, dispatched=True, output="nominated, untested")
            self._append(Actor.MODEL, decision, result)
            return
        if not isinstance(decision, ToolResult):
            decision = ToolResult(
                tool=decision.action,
                dispatched=False,
                code=Refusal.BAD_ARGS,
                message="this job takes one claim about its victim, or a stop",
            )
        self._append(Actor.MODEL, None, decision)
        self.stop = LoopStop.NO_ANSWER

    def _decide(self, schema: dict[str, Any]) -> Decision | ToolResult:
        """One paid decision from the model, or what was wrong with it."""
        assert self.decisions is not None  # noqa: S101 - only a job with a model asks one
        with span("ow.decision", {"ow.step": len(self.steps) + 1}):
            with span("ow.context_pack") as packing:
                messages = pack(self.facts, self.steps, system=self.system, task=self.task)
                packing.set_attribute("ow.messages", len(messages))
                packing.set_attribute(
                    "ow.prompt_bytes", sum(len(m.content.encode("utf-8")) for m in messages)
                )
            reply = self.decisions.decide(messages, schema).receipt
            with span("ow.validation") as validating:
                if reply.outcome is DecisionOutcome.OUTAGE:
                    validating.set_attribute("ow.code", OUTAGE)
                    return ToolResult(
                        tool=None, dispatched=False, code=OUTAGE, message="the model did not answer"
                    )
                checked = self.registry.validate(reply.text, self.handles)
                if isinstance(checked, ToolResult):
                    validating.set_attribute("ow.code", checked.code or "")
                else:
                    validating.set_attribute("ow.action", checked.action)
                return checked

    def _stopped(self, decision: StopDecision) -> None:
        self._append(Actor.MODEL, decision, ToolResult(tool=Tool.STOP, dispatched=True))
        self.stop = decision.args.reason

    # The end ------------------------------------------------------------------

    def finish(self, *, resumed: bool, policy_hash: str) -> JobReport:
        """Freeze the claim, or the best pair, or close the run; replays change nothing.

        A run with a cancellation request freezes nothing: it closes as cancelled, keeping
        every step it took (ADR 0027).
        """
        if self._cancelling():
            self.stop = LoopStop.CANCELLED
            closed = self._cancelled()
            return self._report(resumed, policy_hash, JobEnd.CLOSED, closed, None, None, None)
        decided_by = next(
            (s.actor for s in self.steps if s.result.tool is Tool.SUBMIT and s.result.ok), None
        )
        if self.desk.accepted is None and self.nominated is None and self.references_held:
            found = witnessed_pair(self.steps, self.victim)
            if found is not None:
                polluter, event = found
                self.act(Actor.POLICY, policy.witness(polluter, self.victim, [event]))
                decided_by = Actor.POLICY
        accepted = self.desk.accepted
        verdict: Verdict | None = None
        if accepted is not None:
            self._frozen(accepted)
            end = JobEnd.SUBMITTED
        elif self.nominated is not None:
            self._replayed()
            self._on_to_verifying()
            end = JobEnd.NOMINATED
        else:
            verdict = self._closed()
            end = JobEnd.CLOSED
        if end is JobEnd.CLOSED:
            decided_by = None
        return self._report(
            resumed, policy_hash, end, verdict, accepted, self.nominated, decided_by
        )

    def _report(
        self,
        resumed: bool,
        policy_hash: str,
        end: JobEnd,
        verdict: Verdict | None,
        submission: Submission | None,
        nomination: Nomination | None,
        decided_by: Actor | None,
    ) -> JobReport:
        state = self.ledger.run(self.run_id)
        return JobReport(
            run_id=self.run_id,
            resumed=resumed,
            policy_hash=policy_hash,
            model_id=None if self.provider is None else self.provider.model_id,
            end=end,
            references_held=self.references_held,
            submission=submission,
            nomination=nomination,
            decided_by=decided_by,
            stop=self.stop,
            verdict=verdict,
            steps=tuple(report(step) for step in self.steps),
            decisions_paid=0 if self.decisions is None else len(self.decisions.paid),
            decisions_reused=0 if self.decisions is None else len(self.decisions.reused),
            probes_paid=len(self.runner.paid),
            probes_reused=len(self.runner.reused),
            spent=state.spent,
            limits=state.limits,
        )

    def _recorded(self) -> Verdict | None:
        return self.ledger.run(self.run_id).verdict

    def _cancelling(self) -> bool:
        """Whether the run has a request to honour; a replay asks how its run was closed."""
        if self.stop is LoopStop.CANCELLED:
            return True
        if self.lease is None:
            return self._recorded() is Verdict.CANCELLED
        return self.ledger.cancellation(self.run_id) is not None

    def _cancelled(self) -> Verdict:
        """Close the run as cancelled, its closing event naming the request it honours."""
        if self.lease is None:
            self._replayed()
            return Verdict.CANCELLED
        request = self.ledger.cancellation(self.run_id)
        if request is None:
            raise LedgerIntegrityError(f"run {self.run_id} stopped for a request it does not have")
        lease = self.ledger.renew(self.lease, ttl_ms=LEASE_TTL_MS)
        self.ledger.conclude(lease, Verdict.CANCELLED, reason=request.closing_reason())
        return Verdict.CANCELLED

    def _replayed(self) -> None:
        """Refuse to report a replay of a job whose record ends before its end."""
        if self.lease is None and self.ledger.run(self.run_id).phase in LIVE:
            raise JobUnfinishedError(
                f"run {self.run_id} has not finished; run it without replaying to go on"
            )

    def _frozen(self, accepted: Submission) -> None:
        self._replayed()
        stored = self.stores.submissions.get(self.run_id)
        if stored is not None and stored[1] != accepted:
            raise LedgerIntegrityError(f"run {self.run_id} froze a different claim before")
        if self.lease is None:
            if stored is None:
                raise LedgerIntegrityError(f"the claim run {self.run_id} froze is missing")
            return
        self._not_closing()
        if stored is None:
            self.stores.submissions.put(self.run_id, accepted)
        self._on_to_verifying()

    def _not_closing(self) -> None:
        if self.ledger.run(self.run_id).phase is RunPhase.INCONCLUSIVE:
            raise LedgerIntegrityError(f"run {self.run_id} was closing without a claim before")

    def _on_to_verifying(self) -> None:
        """Hand the run over to the verifier; a replay, which has no lease, changes nothing."""
        if self.lease is None:
            return
        self._not_closing()
        lease = self.ledger.renew(self.lease, ttl_ms=LEASE_TTL_MS)
        if self.ledger.run(self.run_id).phase is RunPhase.EXPLORING:
            self.ledger.advance(lease, RunPhase.VERIFYING)

    def _closed(self) -> Verdict:
        verdict = (
            Verdict.UNSUPPORTED if self.stop is StopReason.UNSUPPORTED else Verdict.INCONCLUSIVE
        )
        self._replayed()
        if self.lease is None:
            recorded = self.ledger.run(self.run_id).verdict
            if recorded is None:
                raise LedgerIntegrityError(f"run {self.run_id} is past exploring with no claim")
            return recorded
        lease = self.ledger.renew(self.lease, ttl_ms=LEASE_TTL_MS)
        if self.ledger.run(self.run_id).phase is RunPhase.EXPLORING:
            self.ledger.advance(lease, RunPhase.INCONCLUSIVE)
        reason = "no reason" if self.stop is None else self.stop.value
        self.ledger.conclude(lease, verdict, reason=reason)
        return verdict
