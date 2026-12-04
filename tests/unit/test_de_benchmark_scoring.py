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
