"""Guard against counting a crash, an unknown or an unrelated alert as a success."""
import csv
import json

import pytest

from evals.audit_de import benchmark as b


def audit(status, rules=(), passed=False):
    return dict(checks=[dict(check_id="design", status=status, required_for_pass=True)],
                findings=[dict(rule_id=rule, severity="HIGH_IMPACT") for rule in rules], passed=passed,
                overall_status="test")


def test_expected_ids_and_negative_checks_are_mandatory():
    case = {"label": "positive", "check": "design", "expected": "R1,R2"}
    assert b.score(case, audit("ISSUE_FOUND", ["R1"]))["verdict"] == "FN"
    assert b.score(case, audit("ISSUE_FOUND", ["R1", "R2"]))["verdict"] == "TP"
    assert b.score({**case, "label": "negative"}, audit("ISSUE_FOUND", ["unexpected"]))["verdict"] == "FP"
    assert b.score({**case, "label": "negative"}, audit("MISSING_EVIDENCE"))["verdict"] == "UNASSESSED"
    assert b.score({**case, "label": "unknown"}, audit("MISSING_EVIDENCE", passed=True))["verdict"] == "UNEXPECTED"
    with pytest.raises(ValueError, match="parse"):
        b.score(case, audit("PARSE_FAILED"))


def test_every_case_and_its_inputs_are_in_the_frozen_inventory():
    cases = list(csv.DictReader((b.HERE / "cases.tsv").read_text().splitlines(), delimiter="\t"))
    names = {"cases.tsv", "protocol.json"} | {c[key] for c in cases for key in b.FILE_FLAGS if c[key]}
    expected = json.loads((b.HERE / "inputs.sha256.json").read_text())
    assert {name: b.digest(b.HERE / name) for name in names} == expected


def test_scorer_rejects_a_wheel_that_does_not_match_the_installed_payload(tmp_path):
    from importlib.metadata import Distribution, PathDistribution
    from zipfile import ZipFile

    files = {
        "bionexus/de.py": "value = 42\n",
        "bionexus_reliability-1.0.dist-info/METADATA": "Name: bionexus-reliability\nVersion: 1.0\n",
        "bionexus_reliability-1.0.dist-info/entry_points.txt": "[console_scripts]\nbionexus = bionexus.de:main\n",
    }
    wheel = tmp_path / "test.whl"
    with ZipFile(wheel, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
            path = tmp_path / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(content.encode("utf-8"))
    info = tmp_path / "bionexus_reliability-1.0.dist-info"
    (info / "RECORD").write_text("".join(f"{name},,\n" for name in files))
    installed: Distribution = PathDistribution(info)
    assert b.verify_wheel(wheel, installed) == b.digest(wheel)
    (tmp_path / "bionexus/de.py").write_text("value = 1\n")
    with pytest.raises(ValueError, match="Installed file differs"):
        b.verify_wheel(wheel, installed)


def test_track_metrics_preserve_empty_denominators_and_unscored_cases():
    from evals.audit_de.review_tracks import summarize

    empty = summarize([])
    assert empty["status"] == "NOT_MEASURED" and empty["false_positive_rate"] is None
    profile = summarize([
        {"label": "positive", "family": "replication", "verdict": "FN"},
        {"label": "negative", "family": "replication", "verdict": "TN"},
        {"label": "negative", "family": "replication", "verdict": "UNASSESSED"},
        {"label": "unknown", "family": "columns", "verdict": "ABSTAIN"},
    ])
    assert profile["status"] == "INCOMPLETE" and profile["case_count"] == 4
    assert profile["recall"] == 0 and profile["false_positive_rate"] is None
    assert profile["by_family"]["columns"]["correct_deferral_rate"] == 1
    assert profile["by_family"]["columns"]["recall"] is None

    from evals.audit_de.review_tracks import maturity_agreement

    labeled = {"expected_maturity": "PRELIMINARY", "observed_maturity": "FRAGILE", "verdict": "FN"}
    assert maturity_agreement([])["agreement"] is None
    assert maturity_agreement([labeled])["agreement"] == 0
    incomplete = maturity_agreement([labeled, {"expected_maturity": "ROBUST", "verdict": "ERROR"}])
    assert incomplete["agreement"] is None and incomplete["compared"] == 1
    assert incomplete["by_reference_label"]["ROBUST"]["MISSING"] == 1
