"""What a guest printed is kept beside its receipt, outside what the ledger commits (ADR 0044)."""

from collections.abc import Sequence
from pathlib import Path

from orderwitness.ledger.metered import ReceiptStore, apart
from orderwitness.ledger.records import digest
from orderwitness.ledger.store import Ledger
from orderwitness.sandbox import Intervention, RunReceipt
from tests.unit.ledger.test_metered import ScriptedRunner, metered, resumed, search, started

PRINTED = "E       AssertionError: assert 'fancy' == 'plain'\r\n1 failed in 0.02s\n"


class PrintingRunner(ScriptedRunner):
    """The scripted world, with a guest that prints what pytest would."""

    def run(
        self, project: Path, order: Sequence[str], intervention: Intervention | None = None
    ) -> RunReceipt:
        made = super().run(project, order, intervention)
        return made.model_copy(update={"output_tail": f"{len(order)} tests\n{PRINTED}"})


def outputs(store: ReceiptStore) -> list[Path]:
    return sorted(store.directory.glob("*.out"))


def test_the_output_is_stored_apart_and_the_ledger_commits_the_receipt_without_it(
    ledger: Ledger, tmp_path: Path
) -> None:
    lease = started(ledger)
    store = ReceiptStore(tmp_path / "receipts")
    search(metered(PrintingRunner(), ledger, store, lease, lease.run_id))
    attempts = ledger.attempts(lease.run_id)
    assert len(outputs(store)) == len(attempts)
    for attempt in attempts:
        text = store.path(attempt.key).read_text(encoding="utf-8")
        assert digest(text) == attempt.receipt_digest
        assert '"output_tail":""' in text
        assert "fancy" not in text
        output = store.output(attempt.key)
        assert output is not None
        assert output.endswith(PRINTED)


def test_a_paid_probe_returns_the_receipt_as_a_replay_will_see_it(
    ledger: Ledger, tmp_path: Path
) -> None:
    lease = started(ledger)
    store = ReceiptStore(tmp_path / "receipts")
    runner = metered(PrintingRunner(), ledger, store, lease, lease.run_id)
    paid = runner.run(Path("unused"), ["t.py::test_polluter", "t.py::test_victim"])
    replayed = metered(ScriptedRunner(), ledger, store, None, lease.run_id).run(
        Path("unused"), ["t.py::test_polluter", "t.py::test_victim"]
    )
    assert paid.output_tail == ""
    assert paid == replayed


def test_a_job_replays_the_same_and_pays_nothing_once_its_outputs_are_gone(
    ledger: Ledger, tmp_path: Path
) -> None:
    lease = started(ledger)
    store = ReceiptStore(tmp_path / "receipts")
    first = search(metered(PrintingRunner(), ledger, store, lease, lease.run_id))
    spent = ledger.run(lease.run_id).spent
    for path in outputs(store):
        path.unlink()
    inner = ScriptedRunner()
    again = metered(inner, ledger, store, resumed(ledger, lease.run_id, store), lease.run_id)
    second = search(again)
    assert inner.calls == []
    assert again.reused == list(range(len(first.probes)))
    assert ledger.run(lease.run_id).spent == spent
    assert second == first
    assert all(store.output(a.key) is None for a in ledger.attempts(lease.run_id))


def test_a_guest_that_printed_nothing_leaves_no_output_file(ledger: Ledger, tmp_path: Path) -> None:
    lease = started(ledger)
    store = ReceiptStore(tmp_path / "receipts")
    search(metered(ScriptedRunner(), ledger, store, lease, lease.run_id))
    assert outputs(store) == []
    assert all(store.output(a.key) is None for a in ledger.attempts(lease.run_id))


def test_a_receipt_stored_before_outputs_were_kept_apart_still_holds_its_own(
    tmp_path: Path,
) -> None:
    store = ReceiptStore(tmp_path / "receipts")
    made = PrintingRunner().run(Path("unused"), ["t.py::test_victim"])
    store.path("k").write_text(made.model_dump_json(), encoding="utf-8")
    assert store.output("k") == made.output_tail
    stored = store.get("k")
    assert stored is not None
    assert stored[1] == made


def test_the_output_is_read_back_byte_for_byte(tmp_path: Path) -> None:
    store = ReceiptStore(tmp_path / "receipts")
    made = PrintingRunner().run(Path("unused"), ["t.py::test_victim"])
    store.put("k", made)
    assert store.output("k") == made.output_tail
    assert store.output_path("k").read_bytes() == made.output_tail.encode("utf-8")


def test_setting_the_output_apart_leaves_everything_else() -> None:
    made = PrintingRunner().run(Path("unused"), ["t.py::test_polluter", "t.py::test_victim"])
    kept = apart(made)
    assert kept.output_tail == ""
    assert kept.model_dump(exclude={"output_tail"}) == made.model_dump(exclude={"output_tail"})
    quiet = made.model_copy(update={"output_tail": ""})
    assert apart(quiet) is quiet
