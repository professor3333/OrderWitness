"""Command-line entry point for the ``ow`` tool."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pydantic import TypeAdapter, ValidationError

from orderwitness import __version__, doctor
from orderwitness.bundle.manifest import (
    MANIFEST_FILE,
    Bundle,
    BundleError,
    export_bundle,
    load_bundle,
)
from orderwitness.bundle.replay import ReplayReport, ReplayStatus, replay_bundle, replay_runner
from orderwitness.bundle.review import Decision, append_review, disposition, read_reviews
from orderwitness.console import (
    EXIT_INFRASTRUCTURE,
    EXIT_INTERRUPTED,
    EXIT_NEGATIVE,
    EXIT_OK,
    EXIT_USAGE,
    InputError,
    add_installed_option,
    add_source_root_option,
    describe,
    existing_source_roots,
    installed_distributions,
    traced,
)
from orderwitness.context.rank import TIER_LABELS, RankedTest, rank_predecessors, victim_names
from orderwitness.controller.job import (
    JobEnd,
    JobReport,
    JobStores,
    ModelRole,
    TreeChangedError,
    ended_run,
    investigate,
    job_identity,
)
from orderwitness.controller.summary import summarize
from orderwitness.evaluation import paired
from orderwitness.existing_tool import NAME as TOOL_NAME
from orderwitness.existing_tool import TIME_LIMIT_S as TOOL_TIME_LIMIT_S
from orderwitness.existing_tool import (
    ToolError,
    ToolOutcome,
    ToolReport,
    module_from_wheel,
    run_tool,
)
from orderwitness.intake.admit import AdmissionError, Admitted, Profiles, admit_delivery
from orderwitness.intake.capture import MAX_CAPTURED_BYTES, capture_incident
from orderwitness.intake.fetch import SkippedError, Stores, fetch_delivery
from orderwitness.intake.github import (
    GitHubApp,
    GitHubRefusedError,
    GitHubUnavailableError,
    load_app_key,
)
from orderwitness.intake.listener import PATH as WEBHOOK_PATH
from orderwitness.intake.listener import WebhookServer, is_loopback
from orderwitness.intake.pull import Pulled, PullReport, pull_deliveries
from orderwitness.intake.snapshot import (
    ArchiveError,
    missing_trees,
    restore_tree,
    snapshot_commit,
    snapshot_root,
)
from orderwitness.intake.webhook import (
    MAX_BODY_BYTES,
    Allowlist,
    IntakeConfigError,
    describe_answer,
    load_secret,
    receive,
)
from orderwitness.intake.worker import (
    MIN_EVERY_S,
    Stop,
    WorkerBusyError,
    exclusive,
    waiting_for_a_job,
)
from orderwitness.ledger import report as ledger_report
from orderwitness.ledger import status as ledger_status
from orderwitness.ledger.backup import (
    BackupError,
    BackupManifest,
    backup,
    restore,
    stop_unfinished,
)
from orderwitness.ledger.cancel import CancelOutcome, CancelReport, cancel
from orderwitness.ledger.decisions import DecisionStore
from orderwitness.ledger.durable import ReceiptStoreError
from orderwitness.ledger.errors import LedgerError, UnknownRunError
from orderwitness.ledger.metered import MeteredSearch, ReceiptStore, metered_search
from orderwitness.ledger.purge import DEFAULT_DAYS as PURGE_DEFAULT_DAYS
from orderwitness.ledger.purge import Retention, purge, retention
from orderwitness.ledger.records import (
    CANCEL_REASON_MAX,
    Delivery,
    DeliveryAnswer,
    IntakeCode,
    digest,
)
from orderwitness.ledger.resume import ReceiptLookup, any_receipt
from orderwitness.ledger.store import Ledger, wall_clock_ms
from orderwitness.model_smoke import describe as describe_smoke
from orderwitness.model_smoke import smoke_local_model
from orderwitness.models.base import StrictModel
from orderwitness.models.candidate import Candidate
from orderwitness.models.enums import ProbeResult, Verdict
from orderwitness.models.handle import StateHandle
from orderwitness.models.incident import GitSha, IncidentManifest, RepositoryUrl, RunnerConfig
from orderwitness.models.signature import FailureSignature
from orderwitness.probe.confirm import ConfirmationReport, confirm_incident
from orderwitness.probe.mechanism import MechanismReport, verify_mechanism
from orderwitness.probe.search import (
    DEFAULT_BUDGET,
    Probe,
    SearchReport,
    SearchStatus,
    Strategy,
    search_polluter,
)
from orderwitness.probe.witness import (
    TRIALS_PER_ARM,
    Recipe,
    Trial,
    WitnessReport,
    check_order_witness,
)
from orderwitness.providers.base import Provider
from orderwitness.providers.llama_server import LlamaServer, ServerMismatchError, ServerStartError
from orderwitness.providers.pins import PINS, QWEN_CODER_1_5B, WeightsError
from orderwitness.providers.recorded import RecordedOnly
from orderwitness.publish.check import CheckError
from orderwitness.publish.publisher import PublishError
from orderwitness.publish.publisher import approve as approve_check
from orderwitness.publish.publisher import publish as publish_check
from orderwitness.sandbox import ContainerRunner, ContainerRunnerError, LocalRunner
from orderwitness.sandbox.sweep import MIN_AGE_S as SWEEP_MIN_AGE_S
from orderwitness.sandbox.sweep import SHORTEST_AGE_S as SWEEP_SHORTEST_AGE_S
from orderwitness.sandbox.sweep import labelled, left_over, remove
from orderwitness.sandbox.vm import DEFAULT_HOME as VM_HOME
from orderwitness.sandbox.vm import DEFAULT_LIMIT_S as VM_LIMIT_S
from orderwitness.sandbox.vm import Machines, checked_shares
from orderwitness.telemetry.export import CONTROLLER
from orderwitness.telemetry.summary import render, summarize_trace
from orderwitness.tree import tree_digest
from orderwitness.verifier.manifest import VerdictRejectedError, check_verdict
from orderwitness.verifier.signing import key_id, load_public_key

_EXIT_HELP = (
    "Exit status 2 means the input was rejected and 3 means the replay infrastructure failed."
)
_CHOOSE_ISOLATION = (
    "choose how replays run. --container IMAGE runs each replay in an isolated "
    "container built from IMAGE. --unsandboxed-local runs them on this machine with your user, "
    "files and network, for trusted projects only."
)

AnyRunner = ContainerRunner | LocalRunner

CANCEL_REASON = "requested with ow cancel"
CANCEL_TTL_MS = 60_000
"""How long ow cancel holds a run it closes itself; it needs only a moment."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ow",
        description=(
            "Explain an order-dependent pytest failure: find the earlier test that "
            "changed shared state and verify the mechanism with controlled replays."
        ),
        epilog=(
            "The commands are listed as the command reference groups them: investigating an "
            "incident, getting a signed verdict and sharing it, running a job ledger, taking "
            "incidents from GitHub, and checking a machine. Each takes --help. The reference, "
            "with every exit status: https://github.com/professor3333/OrderWitness/blob/"
            f"v{__version__}/docs/commands.md"
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    _add_collect_parser(commands)
    _add_confirm_parser(commands)
    _add_search_parser(commands)
    _add_witness_parser(commands)
    _add_investigate_parser(commands)
    _add_verify_parser(commands)
    _add_freeze_parser(commands)
    _add_check_parser(commands)
    _add_export_parser(commands)
    _add_replay_parser(commands)
    _add_review_parser(commands)
    _add_status_parser(commands)
    _add_report_parser(commands)
    _add_cancel_parser(commands)
    _add_backup_parsers(commands)
    _add_purge_parser(commands)
    _add_traces_parser(commands)
    _add_capture_parser(commands)
    _add_intake_parser(commands)
    _add_serve_parser(commands)
    _add_pull_parser(commands)
    _add_fetch_parser(commands)
    _add_snapshot_parser(commands)
    _add_work_parser(commands)
    _add_approve_check_parser(commands)
    _add_publish_check_parser(commands)
    _add_doctor_parser(commands)
    _add_sweep_parser(commands)
    _add_vm_parsers(commands)
    _add_model_smoke_parser(commands)
    _add_compare_parser(commands)
    _add_existing_tool_parser(commands)
    return parser


def _add_isolation_args(parser: argparse.ArgumentParser, *, project: bool = True) -> None:
    parser.add_argument(
        "--project",
        type=Path,
        required=project,
        help="project root to replay" + ("" if project else " (not with --delivery)"),
    )
    parser.add_argument(
        "--python",
        help=(
            "the project's interpreter, with pytest: a host path with --unsandboxed-local, "
            "or a command inside the image with --container (default: python)"
        ),
    )
    isolation = parser.add_mutually_exclusive_group()
    isolation.add_argument(
        "--container", metavar="IMAGE", help="run each replay in an isolated container"
    )
    isolation.add_argument(
        "--unsandboxed-local",
        action="store_true",
        help="run replays on this machine without isolation (trusted projects only)",
    )


def _add_trace_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--trace",
        type=Path,
        metavar="PATH",
        help="append OpenTelemetry spans of this command to a local file, as OTLP JSON lines",
    )


def _add_trial_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--incident", type=Path, required=True, help="incident manifest (JSON)")
    parser.add_argument("--seed", type=int, default=301, help="schedule seed (default: 301)")
    parser.add_argument("--trials", type=int, default=TRIALS_PER_ARM, help=argparse.SUPPRESS)
    parser.add_argument("--json", type=Path, help="also write the full report to this file")


def _add_collect_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    collect = commands.add_parser(
        "collect",
        help="list a project's node IDs in pytest's natural order without running tests",
        description=(
            "Collect node IDs inside the chosen runner and print one per line. Exit status 0 "
            "means collection was complete and 1 means it had errors or found no tests. "
            + _EXIT_HELP
        ),
    )
    _add_isolation_args(collect)
    add_source_root_option(collect)
    add_installed_option(collect)
    collect.add_argument("paths", nargs="*", help="project-relative paths to collect")


def _add_confirm_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    confirm = commands.add_parser(
        "confirm",
        help="check that the victim passes alone and the captured order fails",
        description=(
            f"Replay the victim alone and the incident's full captured order, {TRIALS_PER_ARM} "
            "fresh trials each in a seeded order. Exit status 0 means the incident is "
            "confirmed and 1 means it is not. " + _EXIT_HELP
        ),
    )
    _add_isolation_args(confirm)
    _add_trial_args(confirm)


def _add_search_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    search = commands.add_parser(
        "search",
        help="find the earlier test in the captured order that breaks the victim",
        description=(
            "Replay the captured order and the victim alone, then narrow the predecessors with "
            "order-preserving delta debugging until the failing prefix is 1-minimal. Each probe is "
            "one fresh replay. Exit status 0 means a single polluter was found and 1 means an "
            "interaction, an exhausted budget or an incident that does not reproduce. " + _EXIT_HELP
        ),
    )
    _add_isolation_args(search)
    search.add_argument("--incident", type=Path, required=True, help="incident manifest (JSON)")
    search.add_argument(
        "--budget",
        type=int,
        default=DEFAULT_BUDGET,
        help=f"maximum replays, including the two opening probes (default: {DEFAULT_BUDGET})",
    )
    search.add_argument(
        "--strategy",
        choices=[s.value for s in Strategy],
        default=Strategy.DDMIN.value,
        help=(
            "ddmin narrows the whole prefix; ranked first tests the predecessors that a static "
            "reading of the source says write shared state (default: ddmin)"
        ),
    )
    search.add_argument(
        "--ledger",
        type=Path,
        help=(
            "run the search as a job in this SQLite ledger: every replay is reserved before it "
            "starts and its receipt is kept next to the ledger, so the same search run again "
            "resumes and reuses what was already paid for"
        ),
    )
    search.add_argument("--json", type=Path, help="also write the full report to this file")


def _add_investigate_parser(
    commands: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    investigate = commands.add_parser(
        "investigate",
        help="find the polluter, then the state that explains it, one paid step at a time",
        description=(
            "Run one incident as a job in a ledger. The victim alone and the captured order are "
            "checked first, then the order is narrowed to one polluter as ranked search does. On "
            "that pair, the environment keys the polluter writes are restored one at a time: a "
            "key the victim names first, then those sharing most words with the victim's name. "
            "When it writes several, a pinned local model, if given, chooses which to restore "
            "instead. With --strategy ddmin nothing is ranked: the order is narrowed blindly and "
            "every handle is restored in order of name. Every replay and model call is reserved "
            "in the ledger before it starts, so the same job run again resumes. "
            "--model-decides gives the model less or more to decide, for the comparison of the "
            "product with a one-shot model and a general agent. "
            "With --delivery, a captured delivery in the ledger is run against its commit's "
            "snapshot on the image --profiles approves for its repository (ADR 0037). "
            "Exit status 0 means a claim was made for the independent verifier and 1 means "
            "the job closed without one. " + _EXIT_HELP
        ),
    )
    _add_isolation_args(investigate, project=False)
    investigate.add_argument(
        "--incident", type=Path, help="incident manifest (JSON); not with --delivery"
    )
    investigate.add_argument(
        "--delivery",
        help=(
            "run this captured delivery's incident against its commit's snapshot, both from the "
            "ledger, on its repository's approved image; needs --profiles"
        ),
    )
    _add_trace_arg(investigate)
    investigate.add_argument(
        "--profiles",
        type=Path,
        help="the images the owner approved, one per repository, as JSON (with --delivery)",
    )
    investigate.add_argument(
        "--ledger",
        type=Path,
        required=True,
        help="the job's SQLite ledger; receipts and replies are kept in directories beside it",
    )
    investigate.add_argument(
        "--model",
        choices=sorted(PINS),
        help="ask this pinned local model which of several handles to restore (default: none)",
    )
    investigate.add_argument(
        "--model-decides",
        choices=[role.value for role in ModelRole],
        default=ModelRole.HANDLES.value,
        help=(
            "which of several handles to restore (default), every replay after the references, "
            "or the whole answer at once, which nothing in the job then tests"
        ),
    )
    investigate.add_argument(
        "--reads-code",
        action="store_true",
        help=(
            "let the model locate and read the project's code while it chooses which handle to "
            "restore (policy 7); the code goes only into the model's prompt"
        ),
    )
    investigate.add_argument(
        "--strategy",
        choices=[s.value for s in Strategy],
        default=Strategy.RANKED.value,
        help="ranked (default), or ddmin, the plain search it is compared with",
    )
    investigate.add_argument(
        "--weights", type=Path, help="the model's GGUF file, downloaded by you"
    )
    investigate.add_argument(
        "--server", default="llama-server", help="the llama.cpp server (default: llama-server)"
    )
    investigate.add_argument("--server-log", type=Path, help="keep the server's log in this file")
    investigate.add_argument(
        "--replay",
        action="store_true",
        help=(
            "show a job again from its ledger alone: nothing runs, nothing is spent, and no "
            "model weights are needed"
        ),
    )
    investigate.add_argument(
        "--candidate",
        type=Path,
        help="for a mechanism claim, write the candidate the independent verifier takes",
    )
    investigate.add_argument("--json", type=Path, help="also write the full report to this file")


def _add_intake_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    intake = commands.add_parser(
        "intake",
        help="check one GitHub webhook delivery and store the answer in the ledger",
        description=(
            "Judge one delivery from a GitHub App installation, given as its headers and its "
            "raw body, as the webhook listener would (ADR 0031). The body's size and its "
            "X-Hub-Signature-256 are checked before it is parsed, and a delivery that fails them "
            "is not stored. A signed delivery is stored with its answer before the answer is "
            "given: recorded (a failed workflow run of an approved repository), ignored, or "
            "refused. The same delivery again gets the same answer. Nothing runs because of a "
            "delivery. Exit status 0 means recorded or ignored, and 1 refused. " + _EXIT_HELP
        ),
    )
    intake.add_argument("body", metavar="BODY", type=Path, help="the delivery's raw body")
    intake.add_argument(
        "--headers",
        type=Path,
        required=True,
        help="a JSON object of the delivery's headers, by name",
    )
    intake.add_argument("--ledger", type=Path, required=True, help="the job ledger")
    intake.add_argument(
        "--secret-file",
        type=Path,
        required=True,
        help="the App's webhook secret, in a file only its owner may read (chmod 600)",
    )
    intake.add_argument(
        "--allowlist",
        type=Path,
        required=True,
        help="the installations to accept, each with its one repository, as JSON",
    )


def _add_capture_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    capture = commands.add_parser(
        "capture",
        help="turn a project's own recorded CI run into an incident",
        description=(
            "Read the event stream the recorder wrote during a whole serial pytest run, such as a "
            "red CI job run with --ow-events, and write its first failing test as an incident: "
            "every test that ran before it, in the order its setup ran, then the victim, with the "
            "failure's signature (ADR 0033). The repository and revision are given here, never "
            "read from the stream. A parallel run, a cut-short session, a collection error, a "
            "failure without a signature or a predecessor that did not pass every phase gives no "
            "incident and says why. Exit status 0 means an incident was written and 1 means "
            "there is none. " + _EXIT_HELP
        ),
    )
    capture.add_argument(
        "--events", type=Path, required=True, help="the recorder's event stream (JSON lines)"
    )
    capture.add_argument(
        "--repository", required=True, help="the project's https URL, such as https://host/o/r"
    )
    capture.add_argument(
        "--revision", required=True, help="the full 40-character commit SHA the run tested"
    )
    capture.add_argument("--out", type=Path, required=True, help="where to write the incident")


def _add_pull_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    pull = commands.add_parser(
        "pull",
        help="take new deliveries from the GitHub App's own delivery log, with nothing listening",
        description=(
            "Read the App's webhook delivery log with its own JWT and, oldest first, give each "
            "delivery the ledger has not stored to the same judgment as ow serve and ow intake "
            "(ADR 0042). GitHub logs every delivery for three days, whether or not it arrived, "
            "so the webhook URL may point anywhere. The logged payload is serialized compactly and "
            "used only if those bytes carry the logged signature under the webhook secret; one "
            "that does not is refused and not stored. Pings and deliveries naming no installation "
            "are skipped. Exit status 1 means a delivery was refused or GitHub refused a request, "
            "and 3 that GitHub could not be reached; what was stored before stays stored, and "
            "running it again goes on. " + _EXIT_HELP
        ),
    )
    pull.add_argument("--ledger", type=Path, required=True, help="the job ledger")
    pull.add_argument(
        "--allowlist",
        type=Path,
        required=True,
        help="the installations to accept, each with its one repository, as JSON",
    )
    pull.add_argument(
        "--secret-file",
        type=Path,
        required=True,
        help="the App's webhook secret, in a file only its owner may read (chmod 600)",
    )
    pull.add_argument("--app-client-id", required=True, help="the GitHub App's client ID")
    pull.add_argument(
        "--app-key",
        type=Path,
        required=True,
        help="the App's private key (PEM), in a file only its owner may read (chmod 600)",
    )


def _add_fetch_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    fetch = commands.add_parser(
        "fetch",
        help="fetch each recorded delivery's stream from GitHub and capture its incident",
        description=(
            "For every delivery the ledger recorded and has not fetched, sign an App JWT, ask "
            "for a token limited to the delivery's repository and actions: read, and download "
            "the run's one orderwitness-events artifact, checked against the delivery's run, "
            "repository and commit and bounded in size; then capture it as ow capture does "
            "(ADR 0034). The stream and any incident are kept beside the ledger and the outcome "
            "is recorded once. The token is never stored or printed. If GitHub cannot be "
            "reached, nothing is recorded for that delivery and the command stops with exit "
            "status 3, so running it again tries again. " + _EXIT_HELP
        ),
    )
    fetch.add_argument("--ledger", type=Path, required=True, help="the job ledger")
    fetch.add_argument(
        "--allowlist",
        type=Path,
        required=True,
        help="the installations to accept, each with its one repository, as JSON",
    )
    fetch.add_argument("--app-client-id", required=True, help="the GitHub App's client ID")
    fetch.add_argument(
        "--app-key",
        type=Path,
        required=True,
        help="the App's private key (PEM), in a file only its owner may read (chmod 600)",
    )
    fetch.add_argument(
        "--delivery", help="fetch only this delivery ID; one fetched before shows its outcome"
    )


def _add_snapshot_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    snapshot = commands.add_parser(
        "snapshot",
        help="download the source of each captured delivery's commit from GitHub",
        description=(
            "For every commit a captured delivery names and no snapshot covers, ask for a token "
            "limited to the repository and contents: read, and download the commit's archive; "
            "keep it only if it is that commit and every member passes the checks, read-only "
            "beside the ledger under its tree digest (ADR 0036). Every attempt is recorded, and "
            "only a refused one is tried again. A recorded tree that is missing is downloaded "
            "again and kept only if its digest matches. If GitHub cannot be reached, the command "
            "stops with exit status 3, and running it again tries again. Exit status 1 means a "
            "missing tree could not be restored."
        ),
    )
    snapshot.add_argument("--ledger", type=Path, required=True, help="the job ledger")
    snapshot.add_argument(
        "--allowlist",
        type=Path,
        required=True,
        help="the installations to accept, each with its one repository, as JSON",
    )
    snapshot.add_argument("--app-client-id", required=True, help="the GitHub App's client ID")
    snapshot.add_argument(
        "--app-key",
        type=Path,
        required=True,
        help="the App's private key (PEM), in a file only its owner may read (chmod 600)",
    )


def _add_work_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    work = commands.add_parser(
        "work",
        help="take recorded deliveries through fetch, snapshot and their job",
        description=(
            "One pass over the ledger, or one pass every --every seconds until stopped "
            "(ADR 0040): with --pull-secret-file, first take new deliveries from the App's "
            "delivery log, as ow pull does; fetch every recorded delivery not yet fetched, as ow "
            "fetch does; "
            "snapshot every captured commit without a tree, as ow snapshot does; then run the "
            "job of every delivery the profiles admit, in arrival order, as ow investigate "
            "--delivery does, with the fixed policy. A delivery not yet admitted is reported "
            "once and kept for the next pass. Nothing is published and no model is asked. Only "
            "one worker may hold a ledger. SIGTERM or a first Ctrl-C ends the worker after the "
            "current step. Exit status 2 means the input was rejected or another worker holds "
            "the ledger, and 3 that GitHub or the container engine failed during a single pass."
        ),
    )
    work.add_argument("--ledger", type=Path, required=True, help="the job ledger")
    work.add_argument(
        "--allowlist",
        type=Path,
        required=True,
        help="the installations to accept, each with its one repository, as JSON",
    )
    work.add_argument(
        "--profiles",
        type=Path,
        required=True,
        help="the images the owner approved, one per repository, as JSON",
    )
    work.add_argument("--app-client-id", required=True, help="the GitHub App's client ID")
    work.add_argument(
        "--app-key",
        type=Path,
        required=True,
        help="the App's private key (PEM), in a file only its owner may read (chmod 600)",
    )
    work.add_argument(
        "--every",
        type=int,
        metavar="SECONDS",
        help=f"repeat the pass every SECONDS (at least {MIN_EVERY_S}) until stopped",
    )
    work.add_argument(
        "--pull-secret-file",
        type=Path,
        metavar="SECRET_FILE",
        help=(
            "start each pass with ow pull, checking logged deliveries with this webhook secret "
            "(chmod 600), so that no listener is needed (ADR 0042)"
        ),
    )
    _add_trace_arg(work)


def _add_approve_check_parser(
    commands: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    approve = commands.add_parser(
        "approve-check",
        help="approve posting a bundle's advisory check, for a limited time",
        description=(
            "Render the check a signed bundle would post to the commit it describes, print it, "
            "and record in the ledger your approval of exactly that check, by its digest, for "
            "at most 7 days (ADR 0035). Only a bundle whose decision in force is accepted can be "
            "approved, and a later approval of the same check replaces the earlier one. Nothing "
            "is sent to GitHub. " + _EXIT_HELP
        ),
    )
    approve.add_argument("bundle", type=Path, help="bundle directory")
    approve.add_argument(
        "--public-key", type=Path, required=True, help="the verifier key the verdict must carry"
    )
    approve.add_argument("--ledger", type=Path, required=True, help="the job ledger")
    approve.add_argument("--approver", required=True, help="who approves, as it will be recorded")
    approve.add_argument(
        "--hours",
        type=int,
        default=24,
        choices=range(1, 169),
        metavar="1-168",
        help="how long the approval lasts (default 24)",
    )


def _add_publish_check_parser(
    commands: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    publish = commands.add_parser(
        "publish-check",
        help="post a bundle's approved advisory check to GitHub, once",
        description=(
            "Render the bundle's check again and post it to the commit it describes as the "
            "project's GitHub App, completed and always neutral, with a token limited to the "
            "allowlisted repository and checks: write (ADR 0035). It needs the owner's accepted "
            "decision and an approval of exactly this check in force. The ledger records the "
            "publication before GitHub is asked; if an earlier attempt's answer was lost, the "
            "commit's checks are searched first, so a check is never posted twice. It is posted "
            "only while GitHub shows its commit on a branch it was tested on, so a force-push "
            "that dropped the commit stops it (ADR 0043). Exit status 1 means nothing was "
            "published and why, 2 that the input was rejected, and 3 that GitHub could not be "
            "reached."
        ),
    )
    publish.add_argument("bundle", type=Path, help="bundle directory")
    publish.add_argument(
        "--public-key", type=Path, required=True, help="the verifier key the verdict must carry"
    )
    publish.add_argument("--ledger", type=Path, required=True, help="the job ledger")
    publish.add_argument(
        "--allowlist",
        type=Path,
        required=True,
        help="the installations to accept, each with its one repository, as JSON",
    )
    publish.add_argument(
        "--branch",
        help=(
            "the branch the commit was tested on, for a finding no recorded delivery names; "
            "the commit must still be on it"
        ),
    )
    publish.add_argument("--app-client-id", required=True, help="the GitHub App's client ID")
    publish.add_argument(
        "--app-key",
        type=Path,
        required=True,
        help="the App's private key (PEM), in a file only its owner may read (chmod 600)",
    )


def _add_serve_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    serve = commands.add_parser(
        "serve",
        help="listen for GitHub webhook deliveries on a loopback address",
        description=(
            "Serve POST /webhook on a loopback address, one request at a time, and judge each "
            "delivery as ow intake does, storing the answer in the ledger before the status code "
            "is sent (ADR 0031, ADR 0032). Only a loopback address is accepted: to receive "
            "deliveries from GitHub, forward to it with a tunnel or a reverse proxy. Each answer "
            "is printed as one line; the secret and the bodies never are. Stop it with Ctrl-C. "
            + _EXIT_HELP
        ),
    )
    serve.add_argument("--ledger", type=Path, required=True, help="the job ledger")
    serve.add_argument(
        "--secret-file",
        type=Path,
        required=True,
        help="the App's webhook secret, in a file only its owner may read (chmod 600)",
    )
    serve.add_argument(
        "--allowlist",
        type=Path,
        required=True,
        help="the installations to accept, each with its one repository, as JSON",
    )
    serve.add_argument(
        "--bind", default="127.0.0.1", help="a loopback address to listen on (default: 127.0.0.1)"
    )
    serve.add_argument(
        "--port", type=int, default=8787, help="the port to listen on; 0 picks one (default: 8787)"
    )


def _add_cancel_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    cancel = commands.add_parser(
        "cancel",
        help="stop a job: nothing more is reserved for it, and its run closes as cancelled",
        description=(
            "Record a request in the ledger to cancel a run. The worker running its job stops "
            "before its next replay or model call, freezes nothing and closes the run as "
            "cancelled; the step it is in ends within its own time limit. If no worker holds the "
            "run, because it died, never started or finished its search, the run is closed here: "
            "what it left reserved is released, and what it left dispatched is committed from "
            "its receipt or charged in full. Every receipt and event stays. Exit status 0 means "
            "the run is closed as cancelled and 1 means a worker still holds it and will close "
            "it. " + _EXIT_HELP
        ),
    )
    cancel.add_argument("run", metavar="RUN", help="the run's id, as ow investigate printed it")
    cancel.add_argument("--ledger", type=Path, required=True, help="the job ledger with the run")
    cancel.add_argument(
        "--reason",
        default=CANCEL_REASON,
        help=f"why, kept with the request; at most {CANCEL_REASON_MAX} characters "
        f"(default: {CANCEL_REASON!r})",
    )


def _add_status_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    status = commands.add_parser(
        "status",
        help="show a job ledger's runs, or one run's state, spending and events, changing nothing",
        description=(
            "Read a job ledger without changing it; a worker may go on writing while it is read. "
            "With no run, list every run with its phase or verdict, its lease and what it spent. "
            "With a run, show what it is bound to, its lease and fence, what it spent against "
            "every limit and holds reserved, its attempts, what is in flight, a cancellation "
            "request and how it closed. --events adds the run's event log, which holds digests "
            "and charges, never guest output. Exit status 0 means the ledger was read. "
            + _EXIT_HELP
        ),
    )
    status.add_argument("run", metavar="RUN", nargs="?", help="a run's id; omit it to list them")
    status.add_argument("--ledger", type=Path, required=True, help="the job ledger to read")
    status.add_argument("--events", action="store_true", help="with a run, add its event log")
    status.add_argument(
        "--deliveries",
        action="store_true",
        help="list the webhook deliveries the ledger stored, with their answers, instead of runs",
    )
    status.add_argument(
        "--checks",
        action="store_true",
        help="list the checks approved for publishing and what was posted, instead of runs",
    )


def _add_backup_parsers(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    taking = commands.add_parser(
        "backup",
        help="copy a job ledger and the receipts beside it into a new, checked directory",
        description=(
            "Copy the ledger with SQLite's online backup API, so the copy is consistent even "
            "while a job runs, then the receipt, decision and submission stores beside it. The "
            "copy must pass SQLite's integrity check and hold every receipt and frozen claim the "
            "ledger committed, with the digests it committed. A manifest of every file's SHA-256 "
            "is written last. A backup holds guest output and model replies, so keep it local. "
            "Exit status 0 means the backup is whole. " + _EXIT_HELP
        ),
    )
    taking.add_argument("--ledger", type=Path, required=True, help="the job ledger to back up")
    taking.add_argument(
        "--to",
        type=Path,
        required=True,
        metavar="DIR",
        help="the backup directory; it must not exist yet",
    )
    restoring = commands.add_parser(
        "restore",
        help="rebuild a job ledger from a backup; runs that could still spend are cancelled",
        description=(
            "Check every file of a backup against its manifest, then copy the ledger and its "
            "stores to a new path, where nothing may exist yet. Every run the backup held as "
            "queued, preparing or exploring is then cancelled: the original may have paid for "
            "steps after the backup, and the copy must never pay for them again. Such a run is "
            "closed now, or by ow cancel once a lease recorded in the backup ends. Runs that "
            "froze a claim, and closed runs, stay as they were. Exit status 0 means every run is "
            "settled and 1 means some wait for a lease to end. " + _EXIT_HELP
        ),
    )
    restoring.add_argument(
        "backup", metavar="DIR", type=Path, help="a directory that ow backup wrote"
    )
    restoring.add_argument(
        "--ledger",
        type=Path,
        required=True,
        help="where to put the restored ledger; nothing may exist there yet",
    )


def _add_witness_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    witness = commands.add_parser(
        "witness",
        help="check whether a polluter reproducibly breaks the incident's victim",
        description=(
            "Run the victim alone and after the polluter, in fresh processes, "
            f"{TRIALS_PER_ARM} trials each in a seeded order. Exit status 0 means the order "
            "witness is established and 1 means it is not. " + _EXIT_HELP
        ),
    )
    _add_isolation_args(witness)
    _add_trial_args(witness)
    witness.add_argument("--polluter", required=True, help="node ID of the suspected polluter")


def _add_existing_tool_parser(
    commands: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    tool = commands.add_parser(
        "existing-tool",
        help="run detect-test-pollution on an incident, for the paired comparison",
        description=(
            "Run the pinned detect-test-pollution release for the incident's Python, as its "
            "documentation says, on the captured order, inside the same container boundary as "
            "a replay. It names a polluter and no state; check the pair with ow witness. Exit "
            "status 0 means it named a polluter and 1 means it did not. " + _EXIT_HELP
        ),
    )
    tool.add_argument("--project", type=Path, required=True, help="project root to replay")
    tool.add_argument(
        "--container", metavar="IMAGE", required=True, help="the project's guest image"
    )
    tool.add_argument("--python", help="the interpreter inside the image (default: python)")
    tool.add_argument("--incident", type=Path, required=True, help="incident manifest (JSON)")
    tool.add_argument(
        "--wheels",
        type=Path,
        required=True,
        help="a directory with the pinned wheels, as PyPI serves them; their digests are checked",
    )
    tool.add_argument("--json", type=Path, help="also write the report to this file")
    tool.add_argument("--time-limit", type=float, default=TOOL_TIME_LIMIT_S, help=argparse.SUPPRESS)


def _add_doctor_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    doctor = commands.add_parser(
        "doctor",
        help="check that this machine can run jobs, and the replay boundary from inside a guest",
        description=(
            "Check this machine before it runs jobs (ADR 0048), and print each check as ok, warn "
            "or fail. The container engine must answer, apply seccomp and, to pass without a "
            "warning, run rootless. The guests' seccomp profile must be the one this build ships. "
            "With --image, a canary runs inside the image under the same flags as every replay "
            "and reports what the guest gets: its user, capabilities, no_new_privs, seccomp mode, "
            "a refused process_vm_readv, read-only root and project, a writable /tmp, loopback "
            "only, no name resolution, and the process and memory limits. With --weights, a "
            "local model's file must have its pin's size and SHA-256, and llama-server must "
            "report the pin's build. Less memory or free disk than the blueprint's minimum is a "
            "warning. Exit status 0 means nothing failed and 1 means something did."
        ),
    )
    doctor.add_argument(
        "--image",
        action="append",
        default=[],
        metavar="IMAGE",
        help="run the canary in this image; may be given more than once",
    )
    doctor.add_argument(
        "--weights",
        type=Path,
        action="append",
        default=[],
        metavar="PATH",
        help="check a local model's GGUF file against its pin; may be given more than once",
    )
    doctor.add_argument(
        "--llama-server",
        default="llama-server",
        metavar="PATH",
        help="the llama-server binary whose build --weights checks (default: llama-server)",
    )
    doctor.add_argument(
        "--docker", default="docker", help="the docker-compatible CLI (default: docker)"
    )
    doctor.add_argument("--json", type=Path, help="also write the checks to this file")


def _add_report_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    report = commands.add_parser(
        "report",
        help="report on a job ledger's last hours and say what needs attention, changing nothing",
        description=(
            "Read a job ledger and the receipts beside it without changing them (ADR 0047); a "
            "worker may go on writing. The runs, the leases and what is in flight are read as "
            "they stand. Deliveries, fetches, snapshots, runs admitted and closed, lease claims, "
            "cancellations, attempts settled and what they cost, replays per image, decisions per "
            "pinned model, checks and runs per policy are counted over the last --hours. Receipts "
            "are read only for timing, timeouts, completion, image, model, finish reasons, "
            "retries and tokens, never for a guest's output, a model's text or a node ID. The "
            "report ends with what needs attention: a lease that ended with attempts in flight, "
            "an attempt lost, a receipt missing or not the one the ledger committed, a rise in "
            "replays that timed out or did not finish cleanly, and a check dispatched with no "
            "answer. Exit status 0 means nothing needs attention and 1 means something does. "
            + _EXIT_HELP
        ),
    )
    report.add_argument("--ledger", type=Path, required=True, help="the job ledger to read")
    report.add_argument(
        "--hours",
        type=int,
        default=24,
        metavar="N",
        help="the period: the N hours before now (default: 24)",
    )
    report.add_argument("--json", type=Path, help="also write the report to this file")


def _add_compare_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    compare = commands.add_parser(
        "compare",
        help="compare two arms on the same incidents from a table of outcomes",
        description=(
            "Read a table of outcomes, one row per attempt of an arm on an incident, and compare "
            "two of its arms on every incident (ADR 0049). An arm's score on a positive is the "
            "share of its seeds that end with a mechanism the verifier supports. The report gives "
            "both arms' rates, the mean paired difference with a percentile bootstrap interval "
            "over repositories, the decision that interval and the margin give, the incidents "
            "where the arms disagree, each repository's results, the estimate without each "
            "repository, the paired medians of replays and runner seconds, false mechanism claims "
            "on the controls with their upper bound, and what each supported mechanism cost. A "
            "positive without an outcome for both arms is refused, never left out. Exit status 0 "
            "means the comparison was made and 2 means the input was rejected."
        ),
    )
    compare.add_argument("--outcomes", type=Path, required=True, help="the table of outcomes")
    compare.add_argument("--treatment", required=True, metavar="ARM", help="the arm under test")
    compare.add_argument("--control", required=True, metavar="ARM", help="the arm it is held to")
    compare.add_argument(
        "--margin",
        type=float,
        required=True,
        help="the smallest gain in rate worth having, declared in advance, above 0 and at most 1",
    )
    compare.add_argument(
        "--seed", type=int, required=True, help="the bootstrap's seed, declared before the run"
    )
    compare.add_argument(
        "--resamples",
        type=int,
        default=paired.RESAMPLES,
        metavar="N",
        help=f"bootstrap resamples (default: {paired.RESAMPLES})",
    )
    compare.add_argument(
        "--confidence",
        type=float,
        default=paired.CONFIDENCE,
        help=f"the interval's confidence (default: {paired.CONFIDENCE})",
    )
    compare.add_argument("--json", type=Path, help="also write the comparison to this file")


def _add_traces_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    traces = commands.add_parser(
        "traces",
        help="summarize a trace file: each span's count and durations, refusals and reuse",
        description=(
            "Reads the OTLP JSON lines that --trace appends (ADR 0038). For each span name it "
            "gives the count, the errors, and the p50 and p95 durations by nearest rank; then the "
            "phase changes, the decisions paid, answered from the record or refused, the tool "
            "calls repeated or not dispatched, and the replays paid or answered from the record. "
            "A line that cannot be read, such as one cut short by a crash, is counted and left "
            "out. " + _EXIT_HELP
        ),
    )
    traces.add_argument("trace", type=Path, help="the trace file")


def _add_sweep_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    sweep = commands.add_parser(
        "sweep",
        help="list, or remove, the containers left by a run that was killed outright",
        description=(
            "Every replay removes its container when it ends, but a run killed outright, for "
            "example by SIGKILL, cannot. This lists the labelled containers created long enough "
            "ago that no run still going can own them, and removes them with --remove. Younger "
            "ones are left alone. Exit status 0 means none is left and 1 means some are listed "
            "but were not removed. " + _EXIT_HELP
        ),
    )
    sweep.add_argument(
        "--older-than",
        type=float,
        default=SWEEP_MIN_AGE_S,
        metavar="SECONDS",
        help=(
            "only containers created at least this long ago; keep it above the longest time "
            f"limit of any run still going (default: {SWEEP_MIN_AGE_S:.0f})"
        ),
    )
    sweep.add_argument("--remove", action="store_true", help="remove them, not only list them")
    sweep.add_argument("--docker", default="docker", help=argparse.SUPPRESS)


def _add_vm_parsers(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    building = commands.add_parser(
        "vm-build",
        help="build the base virtual machine that vm-run clones",
        description=(
            "Builds a pinned Linux VM with a rootless container engine, using Lima, and stops it "
            "(ADR 0056). It takes a few minutes and a network connection, once per version of the "
            "VM's template. Exit status 0 means the base is ready. " + _EXIT_HELP
        ),
    )
    running = commands.add_parser(
        "vm-run",
        help="run a command with a disposable virtual machine as its container engine",
        description=(
            "Clones the base VM, seals the clone from the network and from sudo, loads the image "
            "archives, and runs COMMAND on this machine with the clone's engine in place of yours. "
            "The clone is deleted when COMMAND ends, or at the limit. Put -- before COMMAND. Exit "
            "status is COMMAND's own, or 3 if the VM failed or the limit was reached; 2 means the "
            "input was rejected."
        ),
    )
    running.add_argument(
        "--share",
        type=Path,
        action="append",
        default=[],
        metavar="DIR",
        help="a directory COMMAND's replays mount, such as the project; shared read-only, and "
        "nothing else of this machine is; repeat for more",
    )
    running.add_argument(
        "--images",
        type=Path,
        action="append",
        default=[],
        metavar="FILE",
        help="an archive made with docker save, loaded before COMMAND starts; the VM cannot "
        "download or build an image; repeat for more",
    )
    running.add_argument(
        "--limit",
        type=int,
        default=VM_LIMIT_S,
        metavar="SECONDS",
        help="stop COMMAND and delete the VM after this long (default: %(default)s)",
    )
    running.add_argument("--json", type=Path, help="also write what the VM was and how it ended")
    running.add_argument(
        "argv", nargs=argparse.REMAINDER, metavar="-- COMMAND", help="the command and its arguments"
    )
    for parser in (building, running):
        parser.add_argument(
            "--home",
            type=Path,
            default=VM_HOME,
            metavar="DIR",
            help="where the VMs are kept (default: ~/.cache/orderwitness/vm)",
        )
        parser.add_argument(
            "--limactl", default="limactl", metavar="PATH", help="the Lima program to use"
        )
        parser.add_argument("--docker", default="docker", help=argparse.SUPPRESS)


def _add_purge_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    purging = commands.add_parser(
        "purge",
        help="list, or remove, the guest output kept beside a ledger's receipts once it is old",
        description=(
            "A replay's receipt keeps what the guest printed in a file of its own, which may hold "
            "values of the project's state. Nothing reads it once the replay is over, so it can "
            "go without changing anything the ledger committed, and the job still replays "
            "(ADR 0044). This lists the outputs whose replay settled at least --days ago, by the "
            "ledger's own record, and removes them with --remove. Outputs of replays still going "
            "are left alone. Receipts written by 0.7.0 or earlier keep their output inside and are "
            "only counted. Nothing is written to the ledger. Exit status 0 means no output that "
            "old is left and 1 means some are listed but were not removed. " + _EXIT_HELP
        ),
    )
    purging.add_argument("--ledger", type=Path, required=True, help="the job ledger to purge")
    purging.add_argument(
        "--days",
        type=int,
        default=PURGE_DEFAULT_DAYS,
        metavar="N",
        help=f"only output from replays that settled at least N days ago (default: "
        f"{PURGE_DEFAULT_DAYS}); 0 means all of it",
    )
    purging.add_argument("--remove", action="store_true", help="remove it, not only list it")


def _add_verify_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    verify = commands.add_parser(
        "verify",
        help="check whether one shared value is why the polluter breaks the victim",
        description=(
            "Run five arms, three fresh trials each in a seeded order: victim alone, polluter "
            "then victim, restore of the handle, a sham restore of an untouched placebo key, and "
            "a transfer of a fresh donor's captured state into a clean victim. Exit status 0 "
            "means the mechanism is supported and 1 means it is not. " + _EXIT_HELP
        ),
    )
    _add_isolation_args(verify)
    _add_trial_args(verify)
    verify.add_argument("--polluter", required=True, help="node ID of the polluter")
    verify.add_argument(
        "--handle", required=True, help="shared state to test: env:NAME or attr:MODULE:QUALNAME"
    )


def _add_freeze_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    freeze = commands.add_parser(
        "freeze",
        help="freeze a candidate for the independent verifier",
        description=(
            "Pin a claim (incident, polluter, handle) to the project's tree digest and the "
            "content-addressed ID of the container image, and write it as JSON. Only "
            "ow-verifier can turn a candidate into a verdict. " + _EXIT_HELP
        ),
    )
    freeze.add_argument("--project", type=Path, required=True, help="project root to replay")
    freeze.add_argument("--incident", type=Path, required=True, help="incident manifest (JSON)")
    freeze.add_argument("--polluter", required=True, help="node ID of the polluter")
    freeze.add_argument(
        "--handle", required=True, help="shared state to claim: env:NAME or attr:MODULE:QUALNAME"
    )
    freeze.add_argument(
        "--container", required=True, metavar="IMAGE", help="guest image the verifier must use"
    )
    freeze.add_argument("--out", type=Path, required=True, help="where to write the candidate")


def _add_check_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    check = commands.add_parser(
        "check",
        help="check that a verdict was signed by the verifier and not modified",
        description=(
            "Verify a signed verdict with the verifier's public key alone. Exit status 0 means "
            "the verdict is authentic, whatever it says, and 1 means it was rejected: a "
            "different key, an edited field, a malformed document, or a different candidate "
            "than --candidate. " + _EXIT_HELP
        ),
    )
    check.add_argument("--verdict", type=Path, required=True, help="signed verdict (JSON)")
    check.add_argument(
        "--public-key", type=Path, required=True, help="the verifier's public key (PEM)"
    )
    check.add_argument("--candidate", type=Path, help="also require this exact candidate")


def _add_export_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    export = commands.add_parser(
        "export",
        help="package a signed verdict as a bundle to review and replay offline",
        description=(
            "Write a bundle directory: the signed verdict, its candidate, the verifier's public "
            "key, a Markdown report and a manifest with every file's digest and the replay "
            "recipe. The verdict must check against the key. " + _EXIT_HELP
        ),
    )
    export.add_argument("--verdict", type=Path, required=True, help="signed verdict (JSON)")
    export.add_argument(
        "--public-key", type=Path, required=True, help="the verifier's public key (PEM)"
    )
    export.add_argument("--out", type=Path, required=True, help="new bundle directory")


def _add_replay_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    replay = commands.add_parser(
        "replay",
        help="re-run a bundle's arms offline and compare with its signed verdict",
        description=(
            "Check the bundle's integrity and signature, confirm the project is the source tree "
            "the verdict is about, then repeat all five arms in fresh containers. Exit status 0 "
            "means the signed verdict was reproduced and 1 means it was not, or the project "
            "does not match. " + _EXIT_HELP
        ),
    )
    replay.add_argument("manifest", type=Path, help="the bundle's manifest.json")
    replay.add_argument("--project", type=Path, required=True, help="project root to replay")
    replay.add_argument(
        "--public-key",
        type=Path,
        help="require the verdict to be signed by this key (recommended)",
    )
    replay.add_argument(
        "--container",
        metavar="IMAGE",
        help="guest image to use instead of the verifier's, for example one rebuilt from a recipe",
    )
    replay.add_argument("--seed", type=int, help="schedule seed (default: the verdict's own)")
    replay.add_argument("--json", type=Path, help="also write the full replay report here")


def _add_review_parser(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    review = commands.add_parser(
        "review",
        help="record or show the owner's decision on a bundle",
        description=(
            "Append a decision to the bundle's review log, or show the log when no decision is "
            "given. Later decisions supersede earlier ones; nothing is rewritten. " + _EXIT_HELP
        ),
    )
    review.add_argument("bundle", type=Path, help="bundle directory")
    review.add_argument(
        "--decision", choices=["accepted", "rejected", "needs-more-evidence"], help="your decision"
    )
    review.add_argument("--reason", default="", help="why; required when rejecting")
    review.add_argument("--reviewer", help="optional name or role to record with the decision")
    review.add_argument("--public-key", type=Path, help="require this verifier key")


def _add_model_smoke_parser(
    commands: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    smoke = commands.add_parser(
        "model-smoke",
        help="ask a pinned local model fixed synthetic decisions and record how it did",
        description=(
            "Serve a pinned local model with llama.cpp on a private socket, ask it fixed "
            "synthetic decisions twice each through a throwaway ledger, and report how many "
            "replies the registry accepts, whether repeats agree, latency and server memory. "
            "Exit status 2 means the weights are not the pinned file and 3 means the model "
            "server failed."
        ),
    )
    smoke.add_argument(
        "--model",
        choices=sorted(PINS),
        default=QWEN_CODER_1_5B.name,
        help=f"which pinned model (default: {QWEN_CODER_1_5B.name})",
    )
    smoke.add_argument(
        "--weights", type=Path, required=True, help="the model's GGUF file, downloaded by you"
    )
    smoke.add_argument(
        "--server", default="llama-server", help="the llama.cpp server (default: llama-server)"
    )
    smoke.add_argument("--server-log", type=Path, help="keep the server's log in this file")
    smoke.add_argument("--json", type=Path, help="also write the full record to this file")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers: dict[str, Callable[[argparse.Namespace], int]] = {
        "collect": _run_collect,
        "confirm": _run_confirm,
        "search": _run_search,
        "investigate": _run_investigate,
        "cancel": _run_cancel,
        "capture": _run_capture,
        "pull": _run_pull,
        "fetch": _run_fetch,
        "snapshot": _run_snapshot,
        "work": _run_work,
        "approve-check": _run_approve_check,
        "publish-check": _run_publish_check,
        "intake": _run_intake,
        "serve": _run_serve,
        "status": _run_status,
        "doctor": _run_doctor,
        "report": _run_report,
        "compare": _run_compare,
        "backup": _run_backup,
        "restore": _run_restore,
        "witness": _run_witness,
        "existing-tool": _run_existing_tool,
        "verify": _run_verify,
        "freeze": _run_freeze,
        "check": _run_check,
        "export": _run_export,
        "replay": _run_replay,
        "review": _run_review,
        "model-smoke": _run_model_smoke,
        "sweep": _run_sweep,
        "vm-build": _run_vm_build,
        "vm-run": _run_vm_run,
        "purge": _run_purge,
        "traces": _run_traces,
    }
    handler = handlers.get(args.command)
    if handler is None:
        parser.print_help()
        return EXIT_OK
    try:
        return handler(args)
    except InputError as error:
        print(f"ow {args.command}: {error}", file=sys.stderr)
        return EXIT_USAGE
    except ContainerRunnerError as error:
        print(f"ow {args.command}: replay infrastructure failed: {error}", file=sys.stderr)
        return EXIT_INFRASTRUCTURE
    except LedgerError as error:
        print(f"ow {args.command}: the ledger refused: {error} [{error.code}]", file=sys.stderr)
        return EXIT_USAGE


def _run_collect(args: argparse.Namespace) -> int:
    runner = replace(
        _runner(args),
        source_roots=existing_source_roots(args.project, args.source_root),
        distributions=installed_distributions(args.installed),
        bare_command_line=True,
    )
    try:
        result = runner.collect(args.project, args.paths)
    except ValueError as error:
        raise InputError(str(error)) from error
    for nodeid in result.nodeids:
        print(nodeid)
    for nodeid in result.collect_errors:
        print(f"ow collect: collection error in {nodeid}", file=sys.stderr)
    if not result.complete:
        print(f"ow collect: collection incomplete:\n{result.output_tail}", file=sys.stderr)
        return EXIT_NEGATIVE
    return EXIT_OK


def _run_confirm(args: argparse.Namespace) -> int:
    manifest = _load_incident(args.incident)
    runner = _runner(args, manifest.runner)
    report = confirm_incident(
        runner, args.project, manifest, seed=args.seed, trials_per_arm=args.trials
    )
    _write_report(args.json, report)
    print(_confirm_summary(report))
    return EXIT_OK if report.confirmed else EXIT_NEGATIVE


def _run_search(args: argparse.Namespace) -> int:
    manifest = _load_incident(args.incident)
    if args.budget < 2:
        raise InputError("--budget must be at least 2")
    runner = _runner(args, manifest.runner)
    ranking = None
    if args.strategy == Strategy.RANKED.value:
        ranking = rank_predecessors(args.project, manifest.order)
    metered = None
    if args.ledger is None:
        report = search_polluter(
            runner,
            args.project,
            manifest.order,
            manifest.signature,
            budget=args.budget,
            ranking=ranking,
        )
    else:
        metered = _metered_search(args, runner, manifest, ranking)
        report = metered.report
    _write_report(args.json, report)
    ledger_lines = [] if metered is None else _ledger_lines(metered, args.ledger)
    print(_search_summary(report, args.incident, ledger_lines))
    return EXIT_OK if report.status is SearchStatus.POLLUTER_FOUND else EXIT_NEGATIVE


def _metered_search(
    args: argparse.Namespace,
    runner: AnyRunner,
    manifest: IncidentManifest,
    ranking: Sequence[RankedTest] | None,
) -> MeteredSearch:
    path: Path = args.ledger
    image = _image_of(runner)
    with _open_ledger(path) as ledger:
        return metered_search(
            ledger,
            ReceiptStore(path.with_name(path.name + ".receipts")),
            runner,
            args.project,
            manifest,
            source_tree=tree_digest(args.project).sha256,
            image=image,
            budget=args.budget,
            ranking=ranking,
        )


def _image_of(runner: AnyRunner) -> str:
    """The image a job is bound to; a local runner is named by its interpreter's path."""
    if isinstance(runner, ContainerRunner):
        return runner.image_id()
    return "local:" + digest(os.path.abspath(runner.python))


def _open_ledger(path: Path) -> Ledger:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        return Ledger.open(path)
    except (OSError, sqlite3.DatabaseError) as error:
        raise InputError(f"cannot open the ledger {path}: {error}") from error


def _run_investigate(args: argparse.Namespace) -> int:
    with traced(args.trace, CONTROLLER):
        return _investigate(args)


def _investigate(args: argparse.Namespace) -> int:
    approved_image = _from_delivery(args) if args.delivery is not None else None
    if args.project is None or args.incident is None:
        raise InputError("give --project and --incident, or --delivery with --profiles")
    manifest = _load_incident(args.incident)
    if args.weights is not None and args.model is None:
        raise InputError("--weights needs --model")
    if args.model is not None and args.weights is None and not args.replay:
        raise InputError("--model needs --weights, unless the job is only replayed")
    strategy = Strategy(args.strategy)
    if args.model is not None and strategy is not Strategy.RANKED:
        raise InputError("--model needs --strategy ranked: a plain search asks no model")
    role = ModelRole(args.model_decides)
    if args.model is None and role is not ModelRole.HANDLES:
        raise InputError(f"--model-decides {role.value} needs --model")
    if args.reads_code and (args.model is None or role is not ModelRole.HANDLES):
        raise InputError("--reads-code needs --model, choosing handles")
    if args.candidate is not None and args.container is None:
        raise InputError("--candidate needs --container: the verifier replays in containers")
    runner = _runner(args, manifest.runner)
    try:
        image = _image_of(runner)
    except ContainerRunnerError as error:
        if approved_image is None:
            raise
        raise InputError(f"the approved image is not on this machine: {error}") from error
    if approved_image is not None and image != approved_image:
        raise InputError(f"the image found is {image}, not the approved {approved_image}")
    tree = tree_digest(args.project).sha256
    ranking = rank_predecessors(args.project, manifest.order)
    named = victim_names(args.project, manifest.victim)

    def job(provider: Provider | None) -> JobReport:
        with _open_ledger(args.ledger) as ledger:
            try:
                return investigate(
                    ledger,
                    JobStores.beside(args.ledger),
                    runner,
                    manifest,
                    args.project,
                    source_tree=tree,
                    image=image,
                    ranking=ranking,
                    named=named,
                    provider=provider,
                    strategy=strategy,
                    role=role,
                    reads_code=args.reads_code,
                    replay=args.replay,
                )
            except TreeChangedError as error:
                raise InputError(f"the project changed as the job started: {error}") from error

    if args.model is None:
        report = job(None)
    elif args.replay:
        report = job(RecordedOnly(PINS[args.model].model_id))
    else:
        try:
            with LlamaServer(
                PINS[args.model], args.weights, command=(args.server,), log=args.server_log
            ) as provider:
                report = job(provider)
        except WeightsError as error:
            raise InputError(str(error)) from error
        except (ServerStartError, ServerMismatchError) as error:
            print(f"ow investigate: the model server failed: {error}", file=sys.stderr)
            return EXIT_INFRASTRUCTURE
    if args.json is not None:
        args.json.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    print(summarize(report))
    for line in _investigate_next(args, manifest, report, tree, image):
        print(line)
    return EXIT_NEGATIVE if report.end is JobEnd.CLOSED else EXIT_OK


def _from_delivery(args: argparse.Namespace) -> str:
    """Point the job at a captured delivery's incident, snapshot and approved image (ADR 0037)."""
    given = [
        flag
        for flag, value in (
            ("--project", args.project),
            ("--incident", args.incident),
            ("--container", args.container),
            ("--unsandboxed-local", args.unsandboxed_local or None),
        )
        if value is not None
    ]
    if given:
        raise InputError(f"--delivery replaces {', '.join(given)}")
    if args.profiles is None:
        raise InputError("--delivery needs --profiles")
    try:
        profiles = Profiles.load(args.profiles)
    except IntakeConfigError as error:
        raise InputError(str(error)) from error
    with _open_ledger(args.ledger) as ledger:
        try:
            admitted = admit_delivery(ledger, args.ledger, args.delivery, profiles)
        except AdmissionError as error:
            raise InputError(f"delivery {args.delivery} is not admitted: {error}") from error
    args.project, args.incident, args.container = (
        admitted.project,
        admitted.incident,
        admitted.image,
    )
    print(
        f"delivery {args.delivery}: commit {(admitted.delivery.sha or '')[:12]}, tree"
        f" {admitted.tree_sha256[:16]}, image {admitted.image[:19]}"
    )
    return admitted.image


def _investigate_next(
    args: argparse.Namespace,
    manifest: IncidentManifest,
    report: JobReport,
    tree: str,
    image: str,
) -> list[str]:
    submission = report.submission or report.nomination
    if submission is None:
        return []
    if submission.handle is None:
        return [
            "next: the independent verifier checks mechanism claims; check this pair with",
            f"  ow witness --incident {args.incident} --polluter {submission.polluter} ...",
        ]
    if args.candidate is None:
        return [
            "next: freeze it for the independent verifier with --candidate, or with",
            f"  ow freeze --incident {args.incident} --polluter {submission.polluter}"
            f" --handle {submission.handle} ...",
        ]
    try:
        candidate = Candidate(
            schema_version=1,
            incident=manifest,
            polluter=submission.polluter,
            handle=submission.handle,
            project_tree=tree,
            image=image,
        )
    except ValidationError as error:
        raise InputError(f"cannot freeze this candidate:\n{describe(error)}") from error
    args.candidate.write_text(candidate.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return [
        f"froze candidate {candidate.digest()[:16]} in {args.candidate}",
        "next: have the independent verifier replay and sign it:",
        f"  ow-verifier verify --candidate {args.candidate} --project {args.project}"
        " --out verdict.json",
    ]


def _run_intake(args: argparse.Namespace) -> int:
    try:
        secret = load_secret(args.secret_file)
        allowlist = Allowlist.load(args.allowlist)
    except IntakeConfigError as error:
        raise InputError(str(error)) from error
    try:
        headers = json.loads(args.headers.read_text(encoding="utf-8"))
        with args.body.open("rb") as file:
            body = file.read(MAX_BODY_BYTES + 1)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise InputError(f"cannot read the delivery: {error}") from error
    if not isinstance(headers, dict) or not all(
        isinstance(name, str) and isinstance(value, str) for name, value in headers.items()
    ):
        raise InputError(f"{args.headers} must be a JSON object of header names to strings")
    with _open_ledger(args.ledger) as ledger:
        answer = receive(ledger, headers, body, secret=secret, allowlist=allowlist)
    stored = answer.delivery
    print(describe_answer(answer))
    if stored is not None and stored.sha is not None:
        print(
            f"  installation {stored.installation}, repository {stored.repository_id}, commit "
            f"{stored.sha}, run {stored.workflow_run_id} attempt {stored.run_attempt}"
        )
    return EXIT_NEGATIVE if answer.answer is DeliveryAnswer.REFUSED else EXIT_OK


def _run_capture(args: argparse.Namespace) -> int:
    for value, kind, flag in (
        (args.repository, RepositoryUrl, "--repository"),
        (args.revision, GitSha, "--revision"),
    ):
        try:
            TypeAdapter(kind).validate_python(value)
        except ValidationError as error:
            said = str(error.errors()[0]["msg"]).removeprefix("Value error, ")
            raise InputError(f"{flag} {value!r}: {said}") from error
    try:
        with args.events.open("rb") as stream:
            raw = stream.read(MAX_CAPTURED_BYTES + 1)
    except OSError as error:
        raise InputError(f"cannot read {args.events}: {error.strerror}") from error
    got = capture_incident(raw, repository=args.repository, revision=args.revision)
    if got.incident is None:
        print(f"no incident, {got.code}: {got.reason}")
    else:
        print(f"captured: {got.reason}")
    if got.tests_run:
        notes = [f"{got.tests_run} {'test' if got.tests_run == 1 else 'tests'} ran"]
        if got.later_failures:
            failures = "failure" if got.later_failures == 1 else "failures"
            notes.append(f"{got.later_failures} later {failures} left out")
        if got.retried is not None:
            notes.append(f"{got.retried} ran again, which ended the order")
        print(f"  {'; '.join(notes)}")
    if got.incident is None:
        return EXIT_NEGATIVE
    args.out.write_text(got.incident.model_dump_json(indent=2) + "\n")
    print(f"  wrote {args.out} (incident {got.incident.digest()[:12]})")
    return EXIT_OK


def _run_pull(args: argparse.Namespace) -> int:
    try:
        secret = load_secret(args.secret_file)
        allowlist = Allowlist.load(args.allowlist)
        app = GitHubApp(args.app_client_id, load_app_key(args.app_key))
    except IntakeConfigError as error:
        raise InputError(str(error)) from error
    refused = False
    with _open_ledger(args.ledger) as ledger:
        try:
            for item in pull_deliveries(ledger, app, secret=secret, allowlist=allowlist):
                if isinstance(item, Pulled):
                    said = describe_answer(item.answer).split(": ", 1)[1]
                    print(f"delivery {item.delivery_id} ({item.event}): {said}")
                    refused |= item.answer.answer is DeliveryAnswer.REFUSED
                    continue
                print(_pull_summary(item))
        except GitHubUnavailableError as error:
            print(f"ow pull: stopped, GitHub is unavailable: {error}")
            return EXIT_INFRASTRUCTURE
        except GitHubRefusedError as error:
            print(f"ow pull: stopped, GitHub refused: {error}")
            return EXIT_NEGATIVE
    return EXIT_NEGATIVE if refused else EXIT_OK


def _pull_summary(report: PullReport) -> str:
    new = "delivery" if len(report.pulled) == 1 else "deliveries"
    logged = _counted(report.attempts, "logged attempt")
    line = (
        f"pulled {len(report.pulled)} new {new} from {logged}; {report.skipped} skipped "
        "(stored before, pings or naming no installation)"
    )
    if not report.complete:
        line += "\nthe log is longer than one pull reads; its oldest attempts were not read"
    return line


def _run_fetch(args: argparse.Namespace) -> int:
    try:
        allowlist = Allowlist.load(args.allowlist)
        app = GitHubApp(args.app_client_id, load_app_key(args.app_key))
    except IntakeConfigError as error:
        raise InputError(str(error)) from error
    stores = Stores.beside(args.ledger)
    with _open_ledger(args.ledger) as ledger:
        if args.delivery is None:
            waiting = ledger.unfetched()
        else:
            named = [d for d in ledger.deliveries() if d.delivery_id == args.delivery]
            recorded = [d for d in named if d.code is IntakeCode.RECORDED]
            if not recorded:
                raise InputError(f"the ledger recorded no failed run from delivery {args.delivery}")
            waiting = tuple(recorded)
        if not waiting:
            print("nothing to fetch: every recorded delivery has been fetched")
            return EXIT_OK
        for delivery in waiting:
            try:
                fetched = fetch_delivery(
                    ledger, delivery, app=app, allowlist=allowlist, stores=stores
                )
            except SkippedError as error:
                print(f"delivery {delivery.delivery_id}: skipped: {error}")
                continue
            except GitHubUnavailableError as error:
                print(
                    f"delivery {delivery.delivery_id}: not fetched, GitHub is unavailable: {error}"
                )
                return EXIT_INFRASTRUCTURE
            print(f"delivery {delivery.delivery_id}: {fetched.code}: {fetched.reason}")
            if fetched.incident_digest is not None:
                print(f"  incident {stores.incident(fetched.incident_digest)}")
    return EXIT_OK


def _run_snapshot(args: argparse.Namespace) -> int:
    try:
        allowlist = Allowlist.load(args.allowlist)
        app = GitHubApp(args.app_client_id, load_app_key(args.app_key))
    except IntakeConfigError as error:
        raise InputError(str(error)) from error
    root = snapshot_root(args.ledger)
    status = EXIT_OK
    with _open_ledger(args.ledger) as ledger:
        waiting = ledger.unsnapshotted()
        for delivery in waiting:
            commit = f"commit {(delivery.sha or '')[:12]} of repository {delivery.repository_id}"
            try:
                made = snapshot_commit(ledger, delivery, app=app, allowlist=allowlist, root=root)
            except SkippedError as error:
                print(f"{commit}: skipped: {error}")
                continue
            except GitHubUnavailableError as error:
                print(f"{commit}: not snapshotted, GitHub is unavailable: {error}")
                return EXIT_INFRASTRUCTURE
            print(f"{commit}: {made.code}: {made.reason}")
            if made.tree_sha256 is not None:
                print(f"  tree {root / made.tree_sha256}")
        missing = missing_trees(ledger, root)
        for recorded in missing:
            commit = f"commit {recorded.sha[:12]} of repository {recorded.repository_id}"
            try:
                tree = restore_tree(recorded, app=app, allowlist=allowlist, root=root)
            except SkippedError as error:
                print(f"{commit}: tree missing, skipped: {error}")
                continue
            except GitHubRefusedError as error:
                print(f"{commit}: tree missing, not restored: {error}")
                status = EXIT_NEGATIVE
                continue
            except ArchiveError as error:
                print(f"{commit}: tree missing, not restored: {error.reason}")
                status = EXIT_NEGATIVE
                continue
            except GitHubUnavailableError as error:
                print(f"{commit}: tree missing, GitHub is unavailable: {error}")
                return EXIT_INFRASTRUCTURE
            print(f"{commit}: tree restored, {tree.files} files")
            print(f"  tree {tree.path}")
        if not waiting and not missing:
            print("nothing to snapshot: every captured commit has its tree")
    return status


def _run_work(args: argparse.Namespace) -> int:
    if args.every is not None and args.every < MIN_EVERY_S:
        raise InputError(f"--every must be at least {MIN_EVERY_S} seconds")
    try:
        Allowlist.load(args.allowlist)
        Profiles.load(args.profiles)
        load_app_key(args.app_key)
        if args.pull_secret_file is not None:
            load_secret(args.pull_secret_file)
    except IntakeConfigError as error:
        raise InputError(str(error)) from error
    reported: dict[str, str] = {}
    finished: set[str] = set()
    try:
        with exclusive(args.ledger), Stop().installed() as stop:
            if args.every is None:
                status = _work_pass(args, stop, reported, finished)
                if status == EXIT_OK and not reported and not finished:
                    print("nothing to do: no delivery waits for a fetch, a snapshot or a job")
                return status
            print(f"working on {args.ledger} every {args.every} s; stop with Ctrl-C or SIGTERM")
            while not stop:
                try:
                    status = _work_pass(args, stop, reported, finished)
                except InputError as error:
                    print(f"ow work: {error}", file=sys.stderr)
                    status = EXIT_USAGE
                if status == EXIT_INFRASTRUCTURE:
                    print(f"ow work: pass ended early; trying again in {args.every} s")
                stop.wait(args.every)
            print("ow work: stopped")
            return EXIT_OK
    except WorkerBusyError as error:
        raise InputError(str(error)) from error
    except KeyboardInterrupt:
        print("ow work: interrupted; a job cut short resumes from its ledger", file=sys.stderr)
        return EXIT_INTERRUPTED


def _work_pass(
    args: argparse.Namespace, stop: Stop, reported: dict[str, str], finished: set[str]
) -> int:
    """One pass: pull if asked, fetch, snapshot, then each admitted job, through the commands."""
    common = [
        f"--ledger={args.ledger}",
        f"--allowlist={args.allowlist}",
        f"--app-client-id={args.app_client_id}",
        f"--app-key={args.app_key}",
    ]
    if args.pull_secret_file is not None:
        status = main(["pull", *common, f"--secret-file={args.pull_secret_file}"])
        if status in (EXIT_USAGE, EXIT_INFRASTRUCTURE):
            return status
    with _open_ledger(args.ledger) as ledger:
        fetching = bool(ledger.unfetched())
    if fetching and (status := main(["fetch", *common])) != EXIT_OK:
        return status
    root = snapshot_root(args.ledger)
    with _open_ledger(args.ledger) as ledger:
        snapshotting = bool(ledger.unsnapshotted() or missing_trees(ledger, root))
    if not stop and snapshotting:
        status = main(["snapshot", *common])
        if status in (EXIT_USAGE, EXIT_INFRASTRUCTURE):
            return status
    try:
        profiles = Profiles.load(args.profiles)
    except IntakeConfigError as error:
        raise InputError(str(error)) from error
    with _open_ledger(args.ledger) as ledger:
        waiting = [d for d in waiting_for_a_job(ledger) if d.delivery_id not in finished]
        try:
            admissions = {
                d.delivery_id: _admission(ledger, args.ledger, d, profiles) for d in waiting
            }
        except ContainerRunnerError as error:
            print(f"ow work: the container engine failed: {error}", file=sys.stderr)
            return EXIT_INFRASTRUCTURE
        ended = {
            delivery_id
            for delivery_id, admitted in admissions.items()
            if isinstance(admitted, Admitted) and _ended(ledger, admitted)
        }
    if ended:
        finished.update(ended)
        print(_ended_before(len(ended)))
    for delivery in waiting:
        if stop:
            break
        if delivery.delivery_id in ended:
            continue
        reason = admissions[delivery.delivery_id]
        if isinstance(reason, str):
            if reported.get(delivery.delivery_id) != reason:
                print(f"delivery {delivery.delivery_id}: not admitted yet: {reason}")
                reported[delivery.delivery_id] = reason
            continue
        reported.pop(delivery.delivery_id, None)
        job = [
            "investigate",
            f"--delivery={delivery.delivery_id}",
            f"--ledger={args.ledger}",
            f"--profiles={args.profiles}",
        ]
        if args.trace is not None:
            job.append(f"--trace={args.trace}")
        status = main(job)
        if status in (EXIT_OK, EXIT_NEGATIVE):
            finished.add(delivery.delivery_id)
        elif status == EXIT_INFRASTRUCTURE:
            return status
    return EXIT_OK


def _admission(
    ledger: Ledger, path: Path, delivery: Delivery, profiles: Profiles
) -> Admitted | str:
    """The delivery admitted for its job, or why it cannot run as one yet, as ow investigate
    --delivery would check."""
    try:
        admitted = admit_delivery(ledger, path, delivery.delivery_id, profiles)
    except AdmissionError as error:
        return str(error)
    found = ContainerRunner(image=admitted.image).image_id()
    if found != admitted.image:
        return f"the approved image {admitted.image[:19]} is not on this machine"
    return admitted


def _ended(ledger: Ledger, admitted: Admitted) -> bool:
    """Whether the job ow investigate --delivery runs for this delivery has ended (#179)."""
    manifest = _load_incident(admitted.incident)
    identity = job_identity(manifest, source_tree=admitted.tree_sha256, image=admitted.image)
    return ended_run(ledger, identity) is not None


def _ended_before(count: int) -> str:
    whose = "1 delivery's job" if count == 1 else f"{count} deliveries' jobs"
    return (
        f"{whose} ended before this pass and {'is' if count == 1 else 'are'} not run again;"
        " ow investigate --delivery ID --profiles PROFILES --replay shows one"
    )


def _trusted_key(path: Path) -> Ed25519PublicKey:
    try:
        return load_public_key(path.read_bytes())
    except OSError as error:
        raise InputError(f"cannot read public key: {error}") from error
    except ValueError as error:
        raise InputError(f"not an Ed25519 public key: {path}") from error


def _run_approve_check(args: argparse.Namespace) -> int:
    trusted = _trusted_key(args.public_key)
    with _open_ledger(args.ledger) as ledger:
        try:
            approval, check = approve_check(
                ledger,
                args.bundle,
                trusted,
                approver=args.approver,
                lasts_ms=args.hours * 3_600_000,
            )
        except BundleError as error:
            raise InputError(f"bundle rejected: {error}") from error
        except ValidationError as error:
            raise InputError(describe(error)) from error
        except (CheckError, PublishError) as error:
            print(f"not approved: {error}")
            return EXIT_NEGATIVE
    print(f"check for {check.repository} at {check.sha[:12]}: {check.title}")
    print(f"  digest {check.digest()}")
    print("  what will be posted, with the conclusion neutral:")
    for line in check.summary.splitlines():
        print(f"  | {line}")
    print(f"approved by {approval.approver} until {_utc(approval.expires_ms)}")
    return EXIT_OK


def _run_publish_check(args: argparse.Namespace) -> int:
    trusted = _trusted_key(args.public_key)
    try:
        allowlist = Allowlist.load(args.allowlist)
        app = GitHubApp(args.app_client_id, load_app_key(args.app_key))
    except IntakeConfigError as error:
        raise InputError(str(error)) from error
    with _open_ledger(args.ledger) as ledger:
        try:
            publication, check, outcome, place = publish_check(
                ledger, args.bundle, trusted, app=app, allowlist=allowlist, branch=args.branch
            )
        except BundleError as error:
            raise InputError(f"bundle rejected: {error}") from error
        except (CheckError, PublishError, GitHubRefusedError, LedgerError) as error:
            print(f"not published: {error}")
            return EXIT_NEGATIVE
        except GitHubUnavailableError as error:
            print(f"not published, GitHub is unavailable: {error}")
            print("  the attempt is recorded; running this again looks for the check first")
            return EXIT_INFRASTRUCTURE
    print(f"check for {check.repository} at {check.sha[:12]}: {outcome}: {check.title}")
    if place is not None:
        print(f"  the commit is {place}")
    print(f"  {publication.html_url or f'check run {publication.check_run_id}'}")
    return EXIT_OK


def _run_serve(args: argparse.Namespace) -> int:
    if not is_loopback(args.bind):
        raise InputError(
            f"--bind {args.bind} is not a loopback address; forward to the listener with a "
            "tunnel or a reverse proxy instead"
        )
    if not 0 <= args.port <= 65535:
        raise InputError(f"--port must be 0 to 65535, not {args.port}")
    try:
        secret = load_secret(args.secret_file)
        allowlist = Allowlist.load(args.allowlist)
    except IntakeConfigError as error:
        raise InputError(str(error)) from error

    def report(line: str) -> None:
        print(line, flush=True)

    with _open_ledger(args.ledger) as ledger:
        try:
            server = WebhookServer(
                (args.bind, args.port), ledger, secret=secret, allowlist=allowlist, report=report
            )
        except OSError as error:
            raise InputError(f"cannot listen on {args.bind} port {args.port}: {error}") from error
        with server:
            shown = f"[{args.bind}]" if ":" in args.bind else args.bind
            url = f"http://{shown}:{server.server_port}{WEBHOOK_PATH}"
            report(f"listening on {url}; stop with Ctrl-C")
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                report("stopped")
    return EXIT_OK


def _run_cancel(args: argparse.Namespace) -> int:
    if not args.ledger.is_file():
        raise InputError(f"no ledger at {args.ledger}")
    reason = args.reason.strip()
    if not reason or len(reason) > CANCEL_REASON_MAX:
        raise InputError(f"--reason must be 1 to {CANCEL_REASON_MAX} characters")
    with _open_ledger(args.ledger) as ledger:
        report = cancel(
            ledger,
            args.run,
            reason=reason,
            find_receipt=_stored_receipts(args.ledger),
            ttl_ms=CANCEL_TTL_MS,
        )
    for line in _cancel_lines(report, args.ledger):
        print(line)
    if report.outcome is CancelOutcome.WAITING or report.verdict is not Verdict.CANCELLED:
        return EXIT_NEGATIVE
    return EXIT_OK


def _run_status(args: argparse.Namespace) -> int:
    if args.events and args.run is None:
        raise InputError("--events needs a run")
    if args.deliveries and args.run is not None:
        raise InputError("--deliveries lists the ledger's deliveries; give no run")
    if args.checks and (args.run is not None or args.deliveries):
        raise InputError("--checks lists the ledger's approved checks; give no run or --deliveries")
    try:
        reading = Ledger.read(args.ledger)
    except LedgerError as error:
        raise InputError(str(error)) from error
    with reading as ledger:
        if args.deliveries:
            lines = ledger_status.delivery_lines(ledger)
        elif args.checks:
            lines = ledger_status.check_lines(ledger)
        elif args.run is None:
            lines = ledger_status.overview(ledger)
        else:
            try:
                lines = ledger_status.describe(ledger, args.run)
            except UnknownRunError as error:
                raise InputError(f"there is no run {args.run} in {args.ledger}") from error
            if args.events:
                lines += [
                    "  events:",
                    *(f"  {line}" for line in ledger_status.event_lines(ledger, args.run)),
                ]
    print("\n".join(lines))
    return EXIT_OK


def _run_doctor(args: argparse.Namespace) -> int:
    diagnosis = doctor.diagnose(
        docker=args.docker,
        images=args.image,
        weight_files=args.weights,
        llama_server=args.llama_server,
    )
    print("\n".join(doctor.render(diagnosis)))
    _write_report(args.json, diagnosis)
    return EXIT_NEGATIVE if diagnosis.failed else EXIT_OK


def _run_compare(args: argparse.Namespace) -> int:
    try:
        table = paired.Outcomes.model_validate_json(args.outcomes.read_bytes())
    except OSError as error:
        raise InputError(f"cannot read the outcomes: {error}") from error
    except ValidationError as error:
        raise InputError(f"invalid table of outcomes:\n{describe(error)}") from error
    try:
        comparison = paired.compare(
            table.outcomes,
            treatment=args.treatment,
            control=args.control,
            margin=args.margin,
            seed=args.seed,
            resamples=args.resamples,
            confidence=args.confidence,
        )
    except paired.ComparisonError as error:
        raise InputError(str(error)) from error
    print("\n".join(paired.render(comparison)))
    _write_report(args.json, comparison)
    return EXIT_OK


def _run_report(args: argparse.Namespace) -> int:
    if args.hours < 1:
        raise InputError("--hours must be at least 1")
    try:
        reading = Ledger.read(args.ledger)
    except LedgerError as error:
        raise InputError(str(error)) from error
    with reading as ledger:
        stores = ledger_report.Stores.beside(args.ledger)
        report = ledger_report.build(ledger, stores, hours=args.hours)
    print("\n".join(ledger_report.render(report)))
    _write_report(args.json, report)
    return EXIT_NEGATIVE if report.attention else EXIT_OK


def _run_backup(args: argparse.Namespace) -> int:
    try:
        manifest = backup(args.ledger, args.to)
    except BackupError as error:
        raise InputError(str(error)) from error
    except OSError as error:
        raise InputError(f"cannot back up {args.ledger}: {error}") from error
    stored = Counter(entry.path.split("/")[0] for entry in manifest.files)
    print(
        f"backed up {args.ledger} to {args.to} as of {_utc(manifest.taken_ms)}:"
        f" {_inventory(manifest)}"
    )
    print(
        f"  stored: {_counted(stored['receipts'], 'receipt')},"
        f" {_counted(stored['decisions'], 'decision')},"
        f" {_counted(stored['submissions'], 'frozen claim')};"
        " each one the ledger committed has its digest"
    )
    if spending := len(manifest.still_spending):
        print(
            f"  {_counted(spending, 'run')} could still spend; ow restore cancels"
            f" {'it' if spending == 1 else 'them'} in the restored copy"
        )
    return EXIT_OK


def _inventory(manifest: BackupManifest) -> str:
    return ", ".join(
        (
            _counted(manifest.runs, "run"),
            _counted(manifest.attempts, "attempt"),
            _counted(manifest.events, "event"),
        )
    )


def _counted(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"


def _run_restore(args: argparse.Namespace) -> int:
    try:
        manifest = restore(args.backup, args.ledger)
    except BackupError as error:
        raise InputError(str(error)) from error
    except OSError as error:
        raise InputError(f"cannot restore {args.backup}: {error}") from error
    with _open_ledger(args.ledger) as ledger:
        reports = stop_unfinished(
            ledger,
            manifest,
            find_receipt=_stored_receipts(args.ledger),
            ttl_ms=CANCEL_TTL_MS,
        )
    print(
        f"restored {args.ledger} from {args.backup}, a backup as of {_utc(manifest.taken_ms)}:"
        f" {_inventory(manifest)}"
    )
    if not reports:
        print("  no run could still spend; every run is as the backup holds it")
    for report in reports:
        for line in _cancel_lines(report, args.ledger):
            print(f"  {line}")
    if any(report.outcome is CancelOutcome.WAITING for report in reports):
        return EXIT_NEGATIVE
    return EXIT_OK


def _stored_receipts(ledger: Path) -> ReceiptLookup:
    """The receipts a job or search kept beside this ledger, without creating their stores."""
    lookups: list[ReceiptLookup] = []
    receipts, decisions = Path(f"{ledger}.receipts"), Path(f"{ledger}.decisions")
    if receipts.is_dir():
        lookups.append(ReceiptStore(receipts).find)
    if decisions.is_dir():
        lookups.append(DecisionStore(decisions).find)
    return any_receipt(*lookups)


def _cancel_lines(report: CancelReport, ledger: Path) -> list[str]:
    request = report.request
    asked = f"cancellation requested {_utc(request.requested_ms)}: {request.reason}"
    if report.outcome is CancelOutcome.WAITING:
        until = "" if report.held_until_ms is None else f" until {_utc(report.held_until_ms)}"
        return [
            f"run {report.run_id}: {asked}",
            f"  {report.held_by} holds the run{until}; it stops before its next paid step"
            " and closes the run as cancelled",
            "next: if that worker is no longer running, close the run once its lease ends with",
            f"  ow cancel --ledger {ledger} {report.run_id}",
        ]
    verdict = "unknown" if report.verdict is None else report.verdict.value
    if report.outcome is CancelOutcome.ALREADY_CLOSED:
        return [f"run {report.run_id} was already closed as {verdict}; {asked}"]
    lines = [f"run {report.run_id} closed as {verdict}; {asked}"]
    settled = report.settled
    if settled is not None:
        lines.append(
            f"  left open: {len(settled.released)} reserved, released;"
            f" {len(settled.committed)} dispatched, committed from receipts;"
            f" {len(settled.lost)} dispatched, charged in full"
        )
    return lines


def _utc(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def _run_witness(args: argparse.Namespace) -> int:
    manifest = _load_incident(args.incident)
    if args.polluter not in manifest.predecessors:
        raise InputError("--polluter must be a predecessor of the victim")
    runner = _runner(args, manifest.runner)
    report = check_order_witness(
        runner,
        args.project,
        args.polluter,
        manifest.victim,
        manifest.signature,
        seed=args.seed,
        trials_per_arm=args.trials,
    )
    _write_report(args.json, report)
    print(_witness_summary(report))
    return EXIT_OK if report.established else EXIT_NEGATIVE


def _run_traces(args: argparse.Namespace) -> int:
    try:
        with args.trace.open(encoding="utf-8", errors="replace") as lines:
            summary = summarize_trace(lines)
    except OSError as error:
        raise InputError(f"cannot read the trace file {args.trace}: {error.strerror}") from error
    for line in render(summary, str(args.trace)):
        print(line)
    return EXIT_OK


def _run_sweep(args: argparse.Namespace) -> int:
    if args.older_than < SWEEP_SHORTEST_AGE_S:
        raise InputError(
            f"--older-than must be at least {SWEEP_SHORTEST_AGE_S:.0f} seconds: "
            "creating a container can take that long"
        )
    now = datetime.now(UTC)
    containers = labelled(args.docker)
    old = left_over(containers, now, args.older_than)
    younger = len(containers) - len(old)
    kept = (
        f" ({younger} younger {'one' if younger == 1 else 'ones'} left alone: a run may still "
        f"own {'it' if younger == 1 else 'them'})"
        if younger
        else ""
    )
    if not old:
        print(f"no labelled container was created {args.older_than:.0f} s ago or more{kept}")
        return EXIT_OK
    failed = 0
    print(f"{len(old)} labelled {'container' if len(old) == 1 else 'containers'} left over{kept}:")
    for container in old:
        line = f"  {container.name}  {container.state}  {_age(container.age(now))} old"
        if args.remove:
            removed = remove(container, args.docker)
            failed += not removed
            line += "  removed" if removed else "  NOT removed: the engine refused"
        print(line)
    if not args.remove:
        print("next: remove them with\n  ow sweep --remove")
        return EXIT_NEGATIVE
    return EXIT_NEGATIVE if failed else EXIT_OK


def _run_vm_build(args: argparse.Namespace) -> int:
    machines = Machines(home=args.home, limactl=args.limactl, docker=args.docker)
    if machines.base() is None:
        print("building the base VM; this takes a few minutes", file=sys.stderr)
    base = machines.build()
    print(f"base: {base.name}, built with Lima {base.lima}")
    print(f"engine: {base.engine}, rootless, kernel {base.kernel}")
    print("next: put this in front of any command that runs replays")
    print("  ow vm-run --share PROJECT --images IMAGES.tar -- COMMAND")
    return EXIT_OK


def _run_vm_run(args: argparse.Namespace) -> int:
    command = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
    if not command:
        raise InputError("no command given; put it after --")
    if args.limit < 1:
        raise InputError("--limit must be at least 1 second")
    try:
        shares = checked_shares(args.share)
    except ValueError as error:
        raise InputError(f"--share: {error}") from error
    for archive in args.images:
        if not archive.is_file():
            raise InputError(f"--images: not a file: {archive}")
    machines = Machines(home=args.home, limactl=args.limactl, docker=args.docker)
    ran = machines.execute(
        command,
        shares=shares,
        images=args.images,
        limit_s=args.limit,
        say=lambda line: print(f"ow vm-run: {line}", file=sys.stderr),
    )
    _write_report(args.json, ran)
    if ran.exit_status is None:
        print(f"ow vm-run: stopped at the limit of {args.limit} s", file=sys.stderr)
        return EXIT_INFRASTRUCTURE
    return ran.exit_status if ran.exit_status >= 0 else 128 - ran.exit_status


def _run_purge(args: argparse.Namespace) -> int:
    if args.days < 0:
        raise InputError("--days cannot be negative")
    try:
        reading = Ledger.read(args.ledger)
    except LedgerError as error:
        raise InputError(str(error)) from error
    store = Path(f"{args.ledger}.receipts")
    found = Retention((), 0, 0, 0)
    with reading as ledger:
        if store.is_dir():
            try:
                found = retention(
                    ledger, ReceiptStore(store), now_ms=wall_clock_ms(), days=args.days
                )
            except ReceiptStoreError as error:
                raise InputError(str(error)) from error
    plural = "day" if args.days == 1 else "days"
    age = f"settled at least {args.days} {plural} ago" if args.days else "settled so far"
    outputs = len(found.expired)
    if not outputs:
        print(f"no guest output from a replay {age}")
    else:
        size = _size(sum(o.size for o in found.expired))
        unnamed = sum(not o.named for o in found.expired)
        print(
            f"{outputs} guest {'output' if outputs == 1 else 'outputs'} ({size}) from replays "
            f"{age}"
            + (f"; {unnamed} named by no attempt here, aged by file time" if unnamed else "")
        )
    failed = purge(found.expired) if args.remove and outputs else ()
    if args.remove and outputs:
        print(f"  removed {outputs - len(failed)}")
        for output in failed:
            print(f"  NOT removed: {output.path.name}")
    kept = []
    if found.younger:
        kept.append(f"{found.younger} younger {'one' if found.younger == 1 else 'ones'}")
    if found.unsettled:
        kept.append(f"{found.unsettled} of replays still going")
    if kept:
        print(f"kept: {', '.join(kept)}")
    if found.inside:
        holds = (
            "receipt holds its output inside, so it was"
            if found.inside == 1
            else "receipts hold their output inside, so they were"
        )
        print(
            f"{found.inside} older {holds} left alone: removing the output would break the "
            "digest the ledger committed"
        )
    if outputs and not args.remove:
        print("next: remove them with")
        print(f"  ow purge --ledger {args.ledger} --days {args.days} --remove")
        return EXIT_NEGATIVE
    return EXIT_NEGATIVE if failed else EXIT_OK


def _size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KiB"
    return f"{size / (1024 * 1024):.1f} MiB"


def _age(age: timedelta) -> str:
    seconds = age.total_seconds()
    if seconds < 3600:
        return f"{seconds / 60:.0f} min"
    if seconds < 2 * 86400:
        return f"{seconds / 3600:.1f} h"
    return f"{seconds / 86400:.1f} days"


def _run_existing_tool(args: argparse.Namespace) -> int:
    manifest = _load_incident(args.incident)
    if not args.project.is_dir():
        raise InputError(f"project directory not found: {args.project}")
    if not args.wheels.is_dir():
        raise InputError(f"wheel directory not found: {args.wheels}")
    runner = ContainerRunner.for_config(
        args.container, manifest.runner, python=args.python or "python"
    )
    try:
        report = run_tool(
            runner,
            args.project,
            manifest,
            lambda pin: module_from_wheel(args.wheels / pin.wheel, pin),
            time_limit_s=args.time_limit,
        )
    except ToolError as error:
        raise InputError(str(error)) from error
    _write_report(args.json, report)
    print(_tool_summary(report))
    if report.polluter is not None:
        print(
            f"next: check the pair with\n  ow witness --incident {args.incident} "
            f"--polluter {report.polluter} ..."
        )
    return EXIT_OK if report.outcome is ToolOutcome.FOUND else EXIT_NEGATIVE


_TOOL_ENDS = {
    ToolOutcome.FAILS_ALONE: "found no polluter: it saw the victim fail alone",
    ToolOutcome.ORDER_PASSES: "found no polluter: it saw the victim pass after the whole order",
    ToolOutcome.BROKE: "ended with an error",
    ToolOutcome.TIMED_OUT: "reached the time limit",
}


def _tool_summary(report: ToolReport) -> str:
    if report.outcome is ToolOutcome.NOT_COMPATIBLE:
        return f"{TOOL_NAME} was not run: no release declares Python {report.python_version}"
    if report.outcome is ToolOutcome.FOUND:
        said = f"named a polluter: {report.polluter}"
    else:
        said = _TOOL_ENDS[report.outcome]
        if report.error is not None:
            said += f" ({report.error})"
    runs = f"{report.pytest_runs} pytest run{'s' if report.pytest_runs != 1 else ''}"
    return f"{TOOL_NAME} {report.version} {said} ({runs}, {report.wall_ms / 1000:.1f} s)"


def _run_verify(args: argparse.Namespace) -> int:
    manifest = _load_incident(args.incident)
    if args.polluter not in manifest.predecessors:
        raise InputError("--polluter must be a predecessor of the victim")
    try:
        handle = StateHandle.parse(args.handle)
    except ValueError as error:
        raise InputError(f"invalid --handle: {describe(error)}") from error
    runner = _runner(args, manifest.runner)
    report = verify_mechanism(
        runner,
        args.project,
        args.polluter,
        manifest.victim,
        manifest.signature,
        handle,
        seed=args.seed,
        trials_per_arm=args.trials,
    )
    _write_report(args.json, report)
    print(_verify_summary(report))
    return EXIT_OK if report.verdict is Verdict.MECHANISM_SUPPORTED else EXIT_NEGATIVE


def _run_freeze(args: argparse.Namespace) -> int:
    manifest = _load_incident(args.incident)
    if not args.project.is_dir():
        raise InputError(f"project directory not found: {args.project}")
    if args.polluter not in manifest.predecessors:
        raise InputError("--polluter must be a predecessor of the victim")
    try:
        handle = StateHandle.parse(args.handle)
    except ValueError as error:
        raise InputError(f"invalid --handle: {describe(error)}") from error
    image = ContainerRunner(image=args.container).image_id()
    try:
        candidate = Candidate(
            schema_version=1,
            incident=manifest,
            polluter=args.polluter,
            handle=handle,
            project_tree=tree_digest(args.project).sha256,
            image=image,
        )
    except ValidationError as error:
        raise InputError(f"cannot freeze this candidate:\n{describe(error)}") from error
    args.out.write_text(candidate.model_dump_json(indent=2) + "\n")
    print(f"froze candidate {candidate.digest()[:16]}")
    print(f"  polluter: {candidate.polluter}")
    print(f"  victim:   {manifest.victim}")
    print(f"  handle:   {handle}")
    print(f"  tree:     {candidate.project_tree[:16]}")
    print(f"  image:    {image}")
    print("next: have the independent verifier replay and sign it:")
    print(
        f"  ow-verifier verify --candidate {args.out} --project {args.project} --out verdict.json"
    )
    return EXIT_OK


def _run_check(args: argparse.Namespace) -> int:
    try:
        public = load_public_key(args.public_key.read_bytes())
        text = args.verdict.read_text()
    except OSError as error:
        raise InputError(f"cannot read input: {error}") from error
    except ValueError as error:
        raise InputError(f"not an Ed25519 public key: {args.public_key}") from error
    expected = None
    if args.candidate is not None:
        try:
            expected = Candidate.model_validate_json(args.candidate.read_bytes())
        except OSError as error:
            raise InputError(f"cannot read candidate: {error}") from error
        except ValidationError as error:
            raise InputError(f"invalid candidate:\n{describe(error)}") from error
    try:
        signed = check_verdict(text, public, candidate=expected)
    except VerdictRejectedError as error:
        print(f"check: REJECTED: {error}")
        return EXIT_NEGATIVE
    statement = signed.statement
    print(f"check: AUTHENTIC, signed by key {key_id(public)[:16]}")
    print(f"  verdict:   {statement.verdict.value}")
    print(f"  candidate: {statement.candidate_digest[:16]}")
    print(f"  issued:    {statement.issued_at} by uid {statement.verifier.os_uid}")
    if statement.verifier.os_uid == os.getuid():
        print(
            "  note: signed under your own account, so the verifier was not separated from "
            "the controller by operating-system identity"
        )
    return EXIT_OK


def _run_export(args: argparse.Namespace) -> int:
    try:
        text, pem = args.verdict.read_text(), args.public_key.read_bytes()
    except OSError as error:
        raise InputError(f"cannot read input: {error}") from error
    try:
        bundle = export_bundle(text, pem, args.out)
    except BundleError as error:
        raise InputError(str(error)) from error
    print(f"exported bundle {bundle.manifest.name}: {bundle.manifest.verdict.value}")
    for entry in bundle.manifest.files:
        print(f"  {entry.path:<15}{entry.sha256[:16]}  {entry.size} bytes")
    print(f"  {MANIFEST_FILE}")
    print(f"next: read {args.out / 'report.md'}, then replay it:")
    print(f"  ow replay {args.out / MANIFEST_FILE} --project PATH --public-key {args.public_key}")
    return EXIT_OK


def _load_bundle(manifest: Path, public_key: Path | None) -> tuple[Bundle, str | None]:
    trusted = None if public_key is None else _trusted_key(public_key)
    try:
        bundle = load_bundle(manifest, trusted_key=trusted)
    except BundleError as error:
        raise InputError(f"bundle rejected: {error}") from error
    note = None
    if trusted is None:
        note = (
            f"checked against the bundle's own key {bundle.manifest.verifier_key_id[:16]}; "
            "pass --public-key to require a verifier you trust"
        )
    return bundle, note


def _run_replay(args: argparse.Namespace) -> int:
    bundle, note = _load_bundle(args.manifest, args.public_key)
    if not args.project.is_dir():
        raise InputError(f"project directory not found: {args.project}")
    recipe = bundle.manifest.replay
    image = args.container or (recipe.image if recipe is not None else "unused")
    runner = replay_runner(recipe, image) if recipe is not None else None
    report = replay_bundle(bundle, args.project, runner, seed=args.seed)
    _write_report(args.json, report)
    print(_replay_summary(report, note))
    return EXIT_OK if report.status is ReplayStatus.REPRODUCED else EXIT_NEGATIVE


def _run_review(args: argparse.Namespace) -> int:
    bundle, note = _load_bundle(args.bundle / MANIFEST_FILE, args.public_key)
    if args.decision is not None:
        try:
            append_review(
                bundle, Decision(args.decision.replace("-", "_")), args.reason, args.reviewer
            )
        except ValidationError as error:
            raise InputError(describe(error)) from error
    try:
        reviews = read_reviews(bundle)
    except BundleError as error:
        raise InputError(f"review log rejected: {error}") from error
    current = disposition(reviews)
    print(f"bundle {bundle.manifest.name}: verdict {bundle.manifest.verdict.value}")
    if current is None:
        print("  no decision recorded yet")
    for review in reviews:
        marker = "*" if review is current else " "
        who = f" by {review.reviewer}" if review.reviewer else ""
        reason = f": {review.reason}" if review.reason else ""
        print(f" {marker} {review.recorded_at}  {review.decision.value}{who}{reason}")
    if note:
        print(f"  note: {note}")
    return EXIT_OK


def _load_incident(path: Path) -> IncidentManifest:
    try:
        return IncidentManifest.model_validate_json(path.read_bytes())
    except OSError as error:
        raise InputError(f"cannot read incident: {error}") from error
    except ValidationError as error:
        raise InputError(f"invalid incident manifest:\n{describe(error)}") from error


def _runner(args: argparse.Namespace, config: RunnerConfig | None = None) -> AnyRunner:
    """The runner the options chose, set up as ``config`` says or with the defaults."""
    if not args.unsandboxed_local and args.container is None:
        raise InputError(_CHOOSE_ISOLATION)
    if not args.project.is_dir():
        raise InputError(f"project directory not found: {args.project}")
    if config is not None:
        existing_source_roots(args.project, config.source_roots)
    if args.container is not None:
        guest_python = args.python or "python"
        if config is None:
            return ContainerRunner(image=args.container, python=guest_python)
        return ContainerRunner.for_config(args.container, config, python=guest_python)
    if args.python is None:
        raise InputError("--unsandboxed-local needs --python")
    python = Path(args.python)
    if not (python.is_file() and os.access(python, os.X_OK)):
        raise InputError(f"interpreter not found or not executable: {python}")
    return LocalRunner(python=python) if config is None else LocalRunner.for_config(python, config)


def _run_model_smoke(args: argparse.Namespace) -> int:
    pin = PINS[args.model]
    try:
        record = smoke_local_model(pin, args.weights, command=(args.server,), log=args.server_log)
    except WeightsError as error:
        raise InputError(str(error)) from error
    except (ServerStartError, ServerMismatchError) as error:
        print(f"ow model-smoke: the model server failed: {error}", file=sys.stderr)
        return EXIT_INFRASTRUCTURE
    if args.json is not None:
        args.json.write_text(record.model_dump_json(indent=2) + "\n", encoding="utf-8")
    print(describe_smoke(record))
    return EXIT_OK


def _write_report(path: Path | None, report: StrictModel) -> None:
    if path is not None:
        path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")


def _witness_summary(report: WitnessReport) -> str:
    verdict = "ESTABLISHED" if report.established else "NOT ESTABLISHED"
    return "\n".join(
        [
            f"order witness: {verdict}",
            f"  polluter: {report.polluter}",
            f"  victim:   {report.victim}",
            _target_line(report.target),
            f"  victim alone:      {_results(report.results(Recipe.ALONE))}",
            f"  polluter, victim:  {_results(report.results(Recipe.PAIR))}",
            f"  seed: {report.seed}",
            f"  runner: {_runner_label(report.trials)}",
            *_invalid_line(report.trials),
        ]
    )


def _confirm_summary(report: ConfirmationReport) -> str:
    verdict = "CONFIRMED" if report.confirmed else "NOT CONFIRMED"
    return "\n".join(
        [
            f"incident: {verdict}",
            f"  victim:   {report.victim}",
            f"  captured order: {len(report.order)} tests",
            _target_line(report.target),
            f"  victim alone:      {_results(report.results(Recipe.ALONE))}",
            f"  captured order:    {_results(report.results(Recipe.PREFIX))}",
            f"  seed: {report.seed}",
            f"  runner: {_runner_label(report.trials)}",
            *_invalid_line(report.trials),
        ]
    )


def _replay_summary(report: ReplayReport, note: str | None) -> str:
    lines = [
        f"replay: {report.status.value.replace('_', ' ').upper()}",
        f"  bundle:         {report.bundle}",
        f"  signed verdict: {report.signed_verdict.value}",
    ]
    if report.replayed_verdict is not None:
        lines.append(f"  replayed:       {report.replayed_verdict.value} (seed {report.seed})")
        for arm in report.arms:
            signed = sum(r is arm.expected for r in arm.signed)
            replayed = sum(r is arm.expected for r in arm.replayed)
            lines.append(
                f"    {arm.arm.value:<9}signed {signed}/{len(arm.signed)}, "
                f"replayed {replayed}/{len(arm.replayed)} {arm.expected.value}"
            )
        if report.same_image is False:
            lines.append(
                "  note: replayed in a different image than the verifier used: "
                + ", ".join(report.images)
            )
    if report.status is ReplayStatus.PROJECT_MISMATCH:
        lines.append(
            f"  the project's tree digest {report.project_tree[:16]} is not the one the verdict "
            "is about; nothing ran"
        )
    if report.status is ReplayStatus.NOTHING_TO_REPLAY:
        lines.append("  a stale verdict has no trials to repeat")
    if note:
        lines.append(f"  note: {note}")
    return "\n".join(lines)


def _search_summary(report: SearchReport, incident: Path, ledger: Sequence[str] = ()) -> str:
    lines = [
        f"search: {report.status.value.replace('_', ' ').upper()}",
        f"  victim:   {report.victim}",
        f"  captured order: {len(report.captured)} tests",
        f"  strategy: {report.strategy.value}",
    ]
    if report.strategy is Strategy.RANKED:
        writers = sum(1 for ranked in report.ranking if ranked.score > 0)
        lines.append(
            f"  ranking: {writers} of {len(report.ranking)} predecessors write shared state"
        )
        for number, hypothesis in enumerate(report.hypotheses, start=1):
            count = len(hypothesis.suspects)
            outcome = "held" if hypothesis.held else "did not hold"
            lines.append(
                f"  hypothesis {number}: {TIER_LABELS[hypothesis.threshold]} "
                f"({count} suspect{'s' if count != 1 else ''}): {outcome}"
            )
    if report.polluter is not None:
        lines.append(f"  polluter: {report.polluter}")
    elif report.minimal:
        lines.append("  minimal failing prefix:")
        lines += [f"    {nodeid}" for nodeid in report.minimal]
    lines += [
        f"  probes: {len(report.probes)} of {report.budget}",
        f"  runner: {_runner_label(report.probes)}",
        *_invalid_line(report.probes),
        *ledger,
    ]
    if report.polluter is not None:
        lines.append(
            "  next: confirm with three fresh trials per arm:\n"
            f"    ow witness --incident {incident} --polluter {report.polluter} ..."
        )
    return "\n".join(lines)


def _ledger_lines(result: MeteredSearch, path: Path) -> list[str]:
    how = "resumed" if result.resumed else "new"
    lines = [
        f"  ledger: run {result.run_id} ({how}) in {path}",
        f"    replays paid now: {result.paid}; reused from receipts: {result.reused}",
    ]
    if result.lost:
        lines.append(f"    lost earlier and charged in full: {result.lost}")
    lines.append(f"    spent: {result.spent.executions} of {result.limits.executions} replays")
    return lines


def _verify_summary(report: MechanismReport) -> str:
    verdict = report.verdict.value.replace("_", " ").upper()
    return "\n".join(
        [
            f"verdict: {verdict}",
            f"  polluter: {report.polluter}",
            f"  victim:   {report.victim}",
            f"  handle:   {report.handle}",
            _target_line(report.target),
            f"  victim alone:      {_results(report.results(Recipe.ALONE))}",
            f"  polluter, victim:  {_results(report.results(Recipe.PAIR))}",
            f"  restore:           {_results(report.results(Recipe.RESTORE))}",
            f"  sham:              {_results(report.results(Recipe.SHAM))}",
            f"  transfer:          {_results(report.results(Recipe.TRANSFER))}",
            f"  seed: {report.seed}",
            f"  runner: {_runner_label(report.trials)}",
            *_invalid_line(report.trials),
        ]
    )


def _target_line(target: FailureSignature) -> str:
    return f"  target:   {target.phase.value} {target.exception_type} at {target.location}"


def _results(results: Sequence[ProbeResult]) -> str:
    return " ".join(result.value for result in results)


def _invalid_line(trials: Sequence[Trial | Probe]) -> list[str]:
    reasons = sorted({t.observation.reason.value for t in trials if t.observation.reason})
    return [f"  invalid trials:    {', '.join(reasons)}"] if reasons else []


def _runner_label(trials: Sequence[Trial | Probe]) -> str:
    images = {t.image for t in trials}
    if images == {None}:
        return "unsandboxed local"
    return "container " + ", ".join(sorted(i for i in images if i is not None))


if __name__ == "__main__":
    raise SystemExit(main())
