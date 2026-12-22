"""The ``locate`` and ``read`` handlers, over the job's code index (ADR 0029).

``locate`` matches a query against the index and never runs it; each result is issued a span
handle. ``read`` shows an issued span's lines, after checking that its file may be shown and
is still the blob the index saw. Everything a call could be refused for is checked before it
is paid, as the registry's own refusals are, so a replayed job refuses it again without
touching the ledger. The answer is paid for as one read, and its digest is committed.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from orderwitness.context.index import (
    CodeIndex,
    Definition,
    DefinitionKind,
    SourceRefusedError,
    checked_source,
)
from orderwitness.ledger.reads import MeteredReads
from orderwitness.ledger.records import canonical_json, digest
from orderwitness.tools.actions import (
    Decision,
    LocateDecision,
    LocateKind,
    ReadDecision,
    Tool,
)
from orderwitness.tools.handles import HandleTable, Span
from orderwitness.tools.observe import to_text
from orderwitness.tools.registry import MAX_OUTPUT_BYTES, Registry, ToolFailureError

READ_ROOM_BYTES = MAX_OUTPUT_BYTES - 512
"""A read answer stops adding lines here, so the registry's cap never cuts one."""

_KINDS: dict[LocateKind, frozenset[DefinitionKind] | None] = {
    LocateKind.TEST: frozenset({DefinitionKind.TEST}),
    LocateKind.FIXTURE: frozenset({DefinitionKind.FIXTURE}),
    LocateKind.SYMBOL: None,
    LocateKind.WRITER: None,
    LocateKind.READER: None,
}


@dataclass(frozen=True)
class Located:
    definition: Definition
    tier: int
    """0 for an exact match, then weaker ones."""
    edge: str
    """What matched, such as ``writes env TEST_ENV`` or ``name``."""


def locate(index: CodeIndex, query: str, kind: LocateKind) -> list[Located]:
    """Every definition the query matches, strongest match first, then by path and line.

    A query spelled as a state handle, as a job's task lists them, is matched by what the
    handle names: ``env:KEY`` as ``KEY`` and ``attr:MODULE:QUALNAME`` as ``QUALNAME``.
    """
    query = handle_name(query)
    wanted = _KINDS[kind]
    found: list[Located] = []
    for definition in index.definitions:
        if wanted is not None and definition.kind not in wanted:
            continue
        match = _match(definition, query, kind)
        if match is not None:
            found.append(Located(definition, *match))
    return sorted(
        found,
        key=lambda hit: (hit.tier, hit.definition.path, hit.definition.start_line),
    )


def handle_name(query: str) -> str:
    """The name a query spelled as a state handle names, or the query as it is."""
    kind, _, rest = query.partition(":")
    if kind == "env" and rest:
        return rest
    if kind == "attr":
        module, _, qualname = rest.partition(":")
        if module and qualname:
            return qualname
    return query


def _match(definition: Definition, query: str, kind: LocateKind) -> tuple[int, str] | None:
    if kind is LocateKind.WRITER:
        facts = [("writes env", key) for key in definition.env_writes]
        facts += [("writes attribute", target) for target in definition.attribute_writes]
        read = set(definition.env_reads)
        mentioned = [name for name in definition.names if name not in read]
        return _fact_match(facts, mentioned, query)
    if kind is LocateKind.READER:
        return _fact_match([("reads env", key) for key in definition.env_reads], (), query)
    last = definition.qualname.rsplit(".", 1)[-1]
    lowered = query.lower()
    if last == query:
        return 0, "name"
    if last.lower() == lowered or definition.qualname.lower().endswith(lowered):
        return 1, "name"
    if lowered in definition.qualname.lower() or lowered in definition.path.lower():
        return 2, "name"
    return None


def _fact_match(
    facts: list[tuple[str, str]], names: Iterable[str], query: str
) -> tuple[int, str] | None:
    lowered = query.lower()
    for edge, value in facts:
        if value == query:
            return 0, f"{edge} {value}"
    for edge, value in facts:
        if lowered in value.lower():
            return 1, f"{edge} {value}"
    for name in names:
        if name.lower() == lowered:
            return 2, f"mentions {name}"
    return None


class CodeTools:
    """``locate`` and ``read`` for one job, over its index and its pinned tree."""

    def __init__(self, index: CodeIndex, project: Path, reads: MeteredReads) -> None:
        self.index = index
        self.project = project.resolve()
        self.reads = reads

    def register(self, registry: Registry) -> None:
        registry.register(Tool.LOCATE, self.locate)
        registry.register(Tool.READ, self.read)

    def locate(self, decision: Decision, handles: HandleTable) -> str:
        """The definitions the query matches, each issued a span handle, best first."""
        if not isinstance(decision, LocateDecision):
            raise TypeError(f"the locate handler was given a {decision.action} decision")
        args = decision.args
        query = args.query.strip()
        if not query or any(ord(ch) < 32 or ord(ch) == 127 for ch in query):
            raise ToolFailureError("BAD_QUERY", "the query is blank or holds a control character")
        if not self.index.definitions:
            raise ToolFailureError("NO_INDEX", "no Python file in the tree could be indexed")
        hits = locate(self.index, query, args.kind)

        def answer() -> str:
            shown = [self._result(hit, handles) for hit in hits[: args.limit]]
            return to_text({"results": shown, "truncated": len(hits) > args.limit})

        return self._paid(Tool.LOCATE, args.model_dump(mode="json"), answer)

    def read(self, decision: Decision, handles: HandleTable) -> str:
        """Numbered lines of an issued span, from its file as the index saw it."""
        if not isinstance(decision, ReadDecision):
            raise TypeError(f"the read handler was given a {decision.action} decision")
        args = decision.args
        span = handles.span_of(args.span_id)
        try:
            data = checked_source(self.project, span.path, span.blob)
        except SourceRefusedError as error:
            raise ToolFailureError(error.code, str(error)) from None
        lines = data.decode("utf-8", errors="replace").splitlines()

        def answer() -> str:
            first = span.start_line + args.offset
            last = min(span.end_line, first + args.lines - 1, len(lines))
            shown: list[str] = []
            following: int | None = None
            for number in range(first, last + 1):
                candidate = [*shown, f"{number}| {lines[number - 1]}"]
                sized = self._read_answer(args.span_id, span, candidate, number - span.start_line)
                if len(to_text(sized)) > READ_ROOM_BYTES:
                    following = number - span.start_line
                    break
                shown = candidate
            if following is None and last < span.end_line:
                following = last + 1 - span.start_line
            return to_text(self._read_answer(args.span_id, span, shown, following))

        return self._paid(Tool.READ, args.model_dump(mode="json"), answer)

    def _result(self, hit: Located, handles: HandleTable) -> dict[str, object]:
        definition = hit.definition
        span = handles.span(
            Span(
                blob=definition.blob,
                path=definition.path,
                qualname=definition.qualname,
                start_line=definition.start_line,
                end_line=definition.end_line,
            )
        )
        result: dict[str, object] = {
            "span": span,
            "path": definition.path,
            "qualname": definition.qualname,
            "kind": definition.kind.value,
            "lines": [definition.start_line, definition.end_line],
            "edge": hit.edge,
        }
        if definition.kind is DefinitionKind.TEST:
            result["tests"] = [
                test
                for test in handles.issued_tests()
                if handles.node(test).split("[", 1)[0] == definition.test_id
            ]
        return result

    @staticmethod
    def _read_answer(
        span_id: str, span: Span, lines: list[str], following: int | None
    ) -> dict[str, object]:
        return {
            "span": span_id,
            "path": span.path,
            "qualname": span.qualname,
            "blob": span.blob[:12],
            "lines": lines,
            "next_offset": following,
        }

    def _paid(self, tool: Tool, args: dict[str, object], answer: Callable[[], str]) -> str:
        request = digest(canonical_json(args))
        return self.reads.read(tool.value, request, answer).text
