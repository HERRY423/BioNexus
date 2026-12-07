"""Report the frozen DE benchmark and reviewer-submitted cases on the same installed wheel."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from bionexus.contracts import ConclusionMaturity
from bionexus.ivn import (
    NonAuthorReview,
    default_registry_path,
    evaluate_capability,
    load_registry,
    validate_external_review_artifact,
)
from evals.audit_de import benchmark

ROOT = benchmark.HERE.parents[1]
CAPABILITY = "scrna.pseudobulk_de"
SUBJECT_PREFIX = "BNS-014/audit-de/"


def metrics(rows: list[dict]) -> dict:
    labels = Counter(row["label"] for row in rows)
    verdicts = Counter(row["verdict"] for row in rows)

    def rate(success: int, assessed: int, total: int) -> float | None:
        return success / total if total and assessed == total else None

    return {
        "case_count": len(rows),
        "positive": labels["positive"], "negative": labels["negative"], "unknown": labels["unknown"],
        "verdicts": dict(verdicts),
        "recall": rate(verdicts["TP"], verdicts["TP"] + verdicts["FN"], labels["positive"]),
        "false_positive_rate": rate(verdicts["FP"], verdicts["FP"] + verdicts["TN"], labels["negative"]),
        "correct_deferral_rate": rate(verdicts["ABSTAIN"], verdicts["ABSTAIN"] + verdicts["UNEXPECTED"], labels["unknown"]),
    }


def summarize(rows: list[dict]) -> dict:
    by_family: dict[str, list] = {}
    for row in rows:
        by_family.setdefault(row["family"], []).append(row)
    status = "MEASURED" if rows else "NOT_MEASURED"
    if any(row["verdict"] in {"ERROR", "UNASSESSED"} for row in rows):
        status = "INCOMPLETE"
    return {
        "status": status,
        **metrics(rows),
        "by_family": {family: metrics(group) for family, group in sorted(by_family.items())},
    }


def maturity_agreement(rows: list[dict]) -> dict:
    """Compare only precommitted categories. Retain incomplete observations in the denominator."""
    labeled = [row for row in rows if row.get("expected_maturity") is not None]
    pairs: dict[str, Counter] = {}
    matched = compared = 0
    for row in labeled:
        expected = row["expected_maturity"]
        observed = row.get("observed_maturity")
        if observed in {level.value for level in ConclusionMaturity} and row["verdict"] != "ERROR":
            compared += 1
            matched += expected == observed
        else:
            observed = "MISSING"
        pairs.setdefault(expected, Counter())[observed] += 1
    return {"labeled": len(labeled), "compared": compared, "matched": matched,
            "agreement": matched / len(labeled) if labeled and compared == len(labeled) else None,
            "by_reference_label": pairs}


def read_record(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


def load_case(root: Path, review: NonAuthorReview) -> tuple[dict, dict]:
    """Use the existing IVN review, receipt and pre-output locks as the source of labels."""
    artifact = read_record(root / review.review_path)
    receipt = read_record(root / review.verification_receipt_path)
    validate_external_review_artifact(review, artifact, expected_commit=receipt["expected_commit"], repo_root=root)
    lock = artifact["blinding"]
    packet = read_record(root / lock["blinded_packet_path"])
    labels = read_record(root / lock["preoutput_assessment_path"])
    case_id = review.subject_id.removeprefix(SUBJECT_PREFIX)
    if not case_id or packet.get("case_id") != case_id or labels.get("case_id") != case_id:
        raise ValueError("The submission, locked label and reviewed subject must identify the same case")
    if (labels.get("blinded_packet_sha256") != lock["blinded_packet_sha256"]
            or labels.get("system_outputs_seen") is not False or labels.get("reviewer_id") != review.reviewer_id):
        raise ValueError(f"{case_id}: pre-output label must bind the contributor and blinded packet")
    if packet.get("submitted_by") != review.reviewer_id:
        raise ValueError(f"{case_id}: packet must identify the non-author case contributor")
    for field, record in (("source", packet), ("check", labels), ("family", labels)):
        if not isinstance(record.get(field), str) or not record[field].strip():
            raise ValueError(f"{case_id}: missing {field}")
    label, rules = labels.get("label"), labels.get("expected")
    if label not in {"positive", "negative", "unknown"} or not isinstance(rules, list):
        raise ValueError(f"{case_id}: unsupported reference label or expected rules")
    if bool(rules) != (label == "positive") or any(not isinstance(r, str) or not r.strip() or "," in r for r in rules):
        raise ValueError(f"{case_id}: only a positive label takes a nonempty list of expected rule IDs")
    inputs = packet.get("inputs")
    if not isinstance(inputs, dict) or not inputs or inputs.keys() - benchmark.FILE_FLAGS.keys():
        raise ValueError(f"{case_id}: expected native audit input roles")
    case = {**dict.fromkeys(benchmark.FILE_FLAGS, ""), "id": case_id, "label": label,
            "family": labels["family"], "check": labels["check"], "expected": ",".join(rules),
            "evidence": packet["source"], "review_id": review.review_id,
            "review_sha256": review.review_sha256, "reviewer_id": review.reviewer_id,
            "verification_receipt_sha256": review.verification_receipt_sha256,
            "packet_sha256": lock["blinded_packet_sha256"], "label_sha256": lock["preoutput_assessment_sha256"]}
    if "expected_maturity" in labels:
        case["expected_maturity"] = ConclusionMaturity(labels["expected_maturity"]).value
    hashes = {}
    for role, item in inputs.items():
        if not isinstance(item, dict) or not isinstance(item.get("path"), str) or Path(item["path"]).is_absolute():
            raise ValueError(f"{case_id}: {role} requires a repository-relative path")
        path = (root / item["path"]).resolve()
        case[role] = path.relative_to(root).as_posix()
        hashes[role] = benchmark.digest(path)
        if hashes[role] != item["sha256"]:
            raise ValueError(f"{case_id}: {role} bytes differ from the locked packet")
    return case, hashes


def build_tracks(release: dict, root: Path, cli: Path) -> dict:
    registry_path = default_registry_path(root)
    registry = load_registry(registry_path)
    assessment = evaluate_capability(CAPABILITY, registry, repo_root=root)
    exclusions = {r["review_id"]: r["reason"] for r in assessment.excluded_reviews}
    developer = release["cases"]
    seen_inputs = {frozenset(row["input_sha256"].items()) for row in developer}
    seen_ids = {row["id"] for row in developer}
    cases, excluded = [], []
    locks = {}
    for review in registry.reviews:
        if review.capability_id != CAPABILITY or not review.subject_id.startswith(SUBJECT_PREFIX):
            continue
        if review.review_id not in assessment.counted_reviews:
            excluded.append({"review_id": review.review_id, "reason": exclusions[review.review_id]})
            continue
        case, hashes = load_case(root, review)
        key = frozenset(hashes.items())
        if key in seen_inputs or case["id"] in seen_ids:
            raise ValueError(f"{case['id']}: duplicate case ID or input payload")
        seen_ids.add(case["id"])
        seen_inputs.add(key)
        cases.append(case)
        locks[case["id"]] = hashes
    rows = benchmark.run_cases(cases, root, cli)
    for row in rows:
        current = {role: benchmark.digest(root / row[role]) for role in locks[row["id"]]}
        if row["input_sha256"] != locks[row["id"]] or current != locks[row["id"]]:
            raise ValueError(f"{row['id']}: case inputs changed during scoring")
    return {"profile": release["profile"], "wheel_sha256": release["wheel_sha256"],
            "corpus_sha256": release["corpus_sha256"], "scorer_sha256": release["scorer_sha256"],
            "registry_sha256": benchmark.digest(registry_path), "track_reporter_sha256": benchmark.digest(Path(__file__)),
            "developer_curated": summarize(developer),
            "non_author_submissions": {**summarize(rows), "cases": rows, "excluded_reviews": excluded,
                                       "maturity_label_agreement": maturity_agreement(rows)},
            "scientific_authorization": "NONE"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--benchmark-out", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    passed = benchmark.run(args.benchmark_out, args.wheel)
    tracks = build_tracks(read_record(args.benchmark_out), ROOT, benchmark.installed_cli())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(tracks, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(f"Non-author case track: {tracks['non_author_submissions']['status']}")
    return 0 if passed and tracks["non_author_submissions"]["status"] != "INCOMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
