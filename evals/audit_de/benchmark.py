"""Run the public BNS-014 DE profile against the installed audit-de entry point."""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata as metadata
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import sysconfig
import tempfile
import time
from collections import Counter
from datetime import datetime, timezone
from email.parser import BytesParser
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
FILE_FLAGS = {"table": "--de-table", "metadata": "--sample-sheet", "script": "--script", "h5ad": "--h5ad", "execution": "--execution"}
ACTIONABLE = {"BLOCKER", "HIGH_IMPACT"}
THREADS = {"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_wheel(wheel, dist):
    """Bind the executed package payload to the wheel supplied for the release."""
    with ZipFile(wheel) as archive:
        names = archive.namelist()
        headers = [name for name in names if name.endswith(".dist-info/METADATA")]
        if len(headers) != 1:
            raise ValueError("Expected one distribution in the candidate wheel")
        info = BytesParser().parsebytes(archive.read(headers[0]))
        prefix = headers[0].rsplit("/", 1)[0]
        if info["Name"] != dist.metadata["Name"] or info["Version"] != dist.version:
            raise ValueError("Installed distribution and wheel name/version differ")
        payload = {name for name in names if name.startswith("bionexus/") and not name.endswith("/")}
        installed = {str(name).replace(os.sep, "/") for name in dist.files or ()
                     if name.parts[0] == "bionexus" and "__pycache__" not in name.parts}
        if not payload or payload != installed:
            raise ValueError("Installed package inventory differs from the candidate wheel")
        for name in sorted(payload | {headers[0], prefix + "/entry_points.txt"}):
            if archive.read(name) != Path(dist.locate_file(name)).read_bytes():
                raise ValueError(f"Installed file differs from candidate wheel: {name}")
    return digest(wheel)


def score(case, audit):
    checks = {c["check_id"]: c["status"] for c in audit["checks"]}
    findings = sorted({f["rule_id"] for f in audit["findings"] if f["severity"] in ACTIONABLE})
    if any(s == "PARSE_FAILED" for s in checks.values()):
        raise ValueError("input or analysis failed to parse")
    target = checks.get(case["check"])
    if case["label"] == "unknown":
        correct = target == "MISSING_EVIDENCE" and not findings and not audit["passed"]
        verdict = "ABSTAIN" if correct else "UNEXPECTED"
    elif target not in {"ASSESSED", "ISSUE_FOUND"}:
        verdict = "UNASSESSED"
    elif case["label"] == "positive":
        verdict = "TP" if set(case["expected"].split(",")).issubset(findings) else "FN"
    else:
        verdict = "FP" if findings else "TN"
    return {"verdict": verdict, "actionable_rules": findings, "audit_status": audit["overall_status"],
            "missing_required_checks": [c["check_id"] for c in audit["checks"] if c["required_for_pass"] and c["status"] == "MISSING_EVIDENCE"]}


def installed_cli():
    cli = Path(sysconfig.get_path("scripts")) / ("bionexus.exe" if os.name == "nt" else "bionexus")
    if not cli.is_file():
        raise ValueError("Install the candidate in this interpreter's environment first")
    return cli


def run_cases(cases, root, cli):
    records = []
    child_env = {**os.environ, **THREADS}
    child_env.pop("PYTHONPATH", None)
    child_env["PYTHONNOUSERSITE"] = "1"
    with tempfile.TemporaryDirectory() as working:
        for case in cases:
            cmd = [str(cli), "audit-de", "--json"]
            fields = {}
            for role, flag in FILE_FLAGS.items():
                name = case[role]
                if name:
                    file = (root / name).resolve()
                    fields[role] = digest(file)
                    cmd.extend([flag, str(file)])
            row = {**case, "input_sha256": fields}
            start = time.perf_counter()
            try:
                proc = subprocess.run(cmd, cwd=working, capture_output=True, text=True, timeout=120, env=child_env)
                row["seconds"] = round(time.perf_counter() - start, 6)
                if not proc.stdout.strip():
                    error = proc.stderr.strip().splitlines()
                    raise ValueError(f"CLI exit {proc.returncode} produced no JSON: {error[-1] if error else 'no diagnostic'}")
                audit = json.loads(proc.stdout)
                if proc.returncode != (0 if audit["passed"] else 1):
                    raise ValueError(f"unexpected CLI exit {proc.returncode}")
                row.update(score(case, audit))
                if case.get("expected_maturity") is not None:
                    row["observed_maturity"] = (audit.get("evidence_assessment") or {}).get("evidence_maturity")
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
                row.update(verdict="ERROR", error=str(exc), seconds=round(time.perf_counter()-start, 6))
            records.append(row)
    return records


def run(output, wheel=None):
    protocol = json.loads((HERE / "protocol.json").read_text())
    with (HERE / "cases.tsv").open() as stream:
        cases = list(csv.DictReader(stream, delimiter="\t"))
    if len({c["id"] for c in cases}) != len(cases) or Counter(c["label"] for c in cases) != protocol["case_counts"]:
        raise ValueError("Duplicate, missing or unrecognized cases in the frozen DE profile")
    expected_hashes = json.loads((HERE / "inputs.sha256.json").read_text())
    cli = installed_cli()
    dist = metadata.distribution("bionexus-reliability")
    wheel_hash = verify_wheel(wheel, dist) if wheel else None
    used = {"cases.tsv", "protocol.json"} | {case[role] for case in cases for role in FILE_FLAGS if case[role]}
    if {name: digest(HERE / name) for name in used} != expected_hashes:
        raise ValueError("Corpus bytes do not match the frozen input inventory")
    records = run_cases(cases, HERE, cli)
    actual_hashes = {name: digest(HERE / name) for name in sorted(used)}
    if actual_hashes != expected_hashes:
        raise ValueError("Corpus bytes do not match the frozen input inventory")
    tally = Counter(r["verdict"] for r in records)
    npos, nneg = protocol["case_counts"]["positive"], protocol["case_counts"]["negative"]
    recall = tally["TP"] / npos
    n_scored_neg = tally["TN"] + tally["FP"]
    fpr = tally["FP"] / nneg if n_scored_neg == nneg else None
    times = sorted(r["seconds"] for r in records)
    p95 = times[math.ceil(.95 * len(times)) - 1]
    complete = not (tally["UNASSESSED"] or tally["ERROR"] or tally["UNEXPECTED"])
    passed = complete and recall >= protocol["minimum_recall"] and fpr is not None and fpr <= protocol["maximum_false_positive_rate"] and p95 <= protocol["maximum_cold_p95_seconds"]
    report = {"profile": protocol["profile"], "evaluated_at": datetime.now(timezone.utc).isoformat(),
              "package_version": dist.version, "dependency_versions": {name: metadata.version(name) for name in ("numpy","pandas","scipy","anndata")},
              "thread_environment": THREADS, "scored_negative_cases": n_scored_neg, "python": platform.python_version(), "platform": platform.platform(),
              "wheel_sha256": wheel_hash, "corpus_sha256": digest(HERE / "inputs.sha256.json"),
              "scorer_sha256": digest(Path(__file__)), "protocol": protocol, "counts": dict(tally),
              "recall": recall, "false_positive_rate": fpr, "median_seconds": statistics.median(times),
              "p95_seconds": p95, "sum_seconds": sum(times), "complete": complete, "gate": "PASS" if passed else "FAIL",
              "cases": records}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write("\n")
    print(json.dumps({k: report[k] for k in ("counts","recall","false_positive_rate","median_seconds","p95_seconds","gate")}))
    return passed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="New JSON report with per-case outcomes and timing")
    parser.add_argument("--wheel", type=Path, help="Verify installed package bytes against this wheel and record its digest")
    args = parser.parse_args()
    sys.exit(0 if run(args.out, args.wheel) else 1)
