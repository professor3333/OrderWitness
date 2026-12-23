"""OSV is asked in batches, its pages are followed, and an odd answer stops the scan."""

import json

import pytest

from orderwitness.inventory import osv
from orderwitness.inventory.document import Package
from orderwitness.inventory.osv import QUERY_BATCH, Advisory, OsvError, advisories
from orderwitness.inventory.scan import scan_report

YAML = Package("PyPI", "pyyaml", "5.3.1")
GLIBC = Package("Debian:12", "glibc", "2.36-9+deb12u8")
PIP = Package("PyPI", "pip", "23.0.1")
WHEN = "2024-06-01T00:00:00Z"


class Osv:
    """A stand-in for OSV's batch endpoint: fixed advisories, optionally in pages."""

    def __init__(self, known: dict[Package, list[str]], *, page: int = 100) -> None:
        self.known, self.page = known, page
        self.bodies: list[dict[str, object]] = []

    def __call__(self, url: str, body: bytes) -> bytes:
        assert url == QUERY_BATCH
        request = json.loads(body)
        self.bodies.append(request)
        results = []
        for query in request["queries"]:
            package = Package(
                query["package"]["ecosystem"], query["package"]["name"], query["version"]
            )
            start = int(query.get("page_token", "0"))
            ids = self.known.get(package, [])[start : start + self.page]
            result: dict[str, object] = {"vulns": [{"id": i, "modified": WHEN} for i in ids]}
            if start + self.page < len(self.known.get(package, [])):
                result["next_page_token"] = str(start + self.page)
            results.append(result)
        return json.dumps({"results": results}).encode()


def test_each_package_is_asked_once_by_ecosystem_name_and_version() -> None:
    stand_in = Osv({YAML: ["PYSEC-2021-142", "GHSA-8q59-q68h-6hv4"]})
    found = advisories([GLIBC, PIP, YAML], stand_in)
    assert found == {
        GLIBC: (),
        PIP: (),
        YAML: (Advisory("GHSA-8q59-q68h-6hv4", WHEN), Advisory("PYSEC-2021-142", WHEN)),
    }
    assert stand_in.bodies == [
        {
            "queries": [
                {
                    "package": {"name": "glibc", "ecosystem": "Debian:12"},
                    "version": "2.36-9+deb12u8",
                },
                {"package": {"name": "pip", "ecosystem": "PyPI"}, "version": "23.0.1"},
                {"package": {"name": "pyyaml", "ecosystem": "PyPI"}, "version": "5.3.1"},
            ]
        }
    ]


def test_result_pages_are_followed_for_the_package_that_has_them() -> None:
    ids = [f"DEBIAN-CVE-2024-{n:04d}" for n in range(7)]
    stand_in = Osv({GLIBC: ids}, page=3)
    found = advisories([GLIBC, PIP], stand_in)
    assert [advisory.id for advisory in found[GLIBC]] == ids
    assert [len(body["queries"]) for body in stand_in.bodies] == [2, 1, 1]  # type: ignore[arg-type]


def test_queries_go_in_batches_no_larger_than_osv_accepts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(osv, "BATCH_SIZE", 2)
    stand_in = Osv({})
    advisories([GLIBC, PIP, YAML], stand_in)
    assert [len(body["queries"]) for body in stand_in.bodies] == [2, 1]  # type: ignore[arg-type]


def test_a_package_with_endless_pages_stops_the_scan(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(osv, "MAX_PAGES", 2)
    with pytest.raises(OsvError, match=r"glibc 2.36-9\+deb12u8 has too many result pages"):
        advisories([GLIBC], Osv({GLIBC: [f"DEBIAN-CVE-{n}" for n in range(10)]}, page=1))


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (b'{"results": []}', "OSV answered 0 of 1 queries"),
        (b"<html>busy</html>", "OSV answered something unexpected"),
        (b'{"results": [{"vulns": [{"id": "../../etc", "modified": "x"}]}]}', "unexpected"),
    ],
)
def test_an_answer_that_is_not_an_osv_answer_stops_the_scan(answer: bytes, message: str) -> None:
    with pytest.raises(OsvError, match=message):
        advisories([YAML], lambda _url, _body: answer)


def test_the_report_counts_each_recipe_and_lists_each_affected_package_once() -> None:
    found = {
        YAML: (Advisory("PYSEC-2021-142", WHEN),),
        GLIBC: (Advisory("DEBIAN-CVE-2010-4756", WHEN), Advisory("DEBIAN-CVE-2019-1010022", WHEN)),
        PIP: (),
    }
    report = scan_report(
        {"parse_it": [YAML, GLIBC, PIP], "knack": [GLIBC, PIP]},
        found,
        scanned_at="2026-12-23T09:00:00Z",
        client="orderwitness 0.8.0",
    )
    assert report["packages"] == 3
    assert report["affected_packages"] == 2
    assert report["by_ecosystem"] == {
        "Debian:12": {"packages": 1, "affected_packages": 1, "advisories": 2},
        "PyPI": {"packages": 2, "affected_packages": 1, "advisories": 1},
    }
    assert report["by_recipe"]["knack"] == {
        "packages": 2,
        "affected_packages": 1,
        "advisories": {"Debian:12": 2},
    }
    assert [(entry["name"], entry["recipes"]) for entry in report["affected"]] == [
        ("glibc", ["knack", "parse_it"]),
        ("pyyaml", ["parse_it"]),
    ]
    with pytest.raises(ValueError, match="1 packages were never asked about"):
        scan_report({"x": [YAML]}, {}, scanned_at="", client="")
