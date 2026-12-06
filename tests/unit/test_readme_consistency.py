"""Check the public onboarding path, skill inventory grades and published CI claims."""

import re
import sys
from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

_README = (_REPO_ROOT / "README.md").read_text(encoding="utf-8")
_REGISTRY = yaml.safe_load((_REPO_ROOT / "bionexus.registry.yaml").read_text(encoding="utf-8"))
_COMPAT = (_REPO_ROOT / "docs" / "compatibility-matrix.md").read_text(encoding="utf-8")
_CI = yaml.safe_load((_REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))


def test_homepage_leads_to_a_review_and_skill_grades_live_in_the_inventory():
    assert "bionexus audit-de --demo --bundle review-demo" in _README
    assert "review-demo/REVIEW.md" in _README
    assert "**Grade " not in _README
    skills = _REPO_ROOT / "skills"
    catalog = (skills / "README.md").read_text(encoding="utf-8")
    expected = {
        entry["name"]: entry["grade"]
        for section in _REGISTRY["skills"].values()
        for entry in section
    }
    rows = re.findall(r"^\| \[`([a-z0-9-]+)`\]\(([^)]+)\) \| `([^`]+)` \|", catalog, re.MULTILINE)
    assert rows
    assert len(rows) == len(expected)
    assert {name: grade for name, _, grade in rows} == expected
    for name, target, _ in rows:
        assert Path(target).parent == Path(name)
        assert (skills / target).is_file()


def test_readme_does_not_cite_unverifiable_static_scores():
    """README must not carry static score numbers that no CI job produces."""
    # The eval CRI is environment-dependent and must be cited from a generated
    # report, never hardcoded in a badge or feature list.
    assert not re.search(r"CRI[^\n]{0,24}\d{1,3}\.\d\s*%", _README), (
        "README cites a hardcoded CRI percentage; cite the generated report instead "
        "(evals/reports/benchmark_report.md)."
    )
    # Test counts drift with the suite; badge must not pin a stale number.
    assert not re.search(r"Tests-\d+\+?\s*Passed", _README), (
        "README badge pins a static test-pass count; remove the number or generate it in CI."
    )


def test_readme_ci_badge_is_live_github_actions_status():
    """CI status must come from Actions, not a static shields 'Passing' image."""
    assert not re.search(r"img\.shields\.io/badge/[^)\s]*[Pp]assing", _README)
    assert re.search(
        r"https://github.com/HERRY423/BioNexus/actions/workflows/ci\.yml/badge\.svg",
        _README,
    ), "README must use the live GitHub Actions badge for ci.yml"


def test_live_host_benchmark_report_is_quarantined():
    """The architecture write-up must not be citable as a second 100% report."""
    text = (_REPO_ROOT / "docs" / "reports" / "live_host_benchmark_report.md").read_text(
        encoding="utf-8"
    )
    assert "DO NOT CITE" in text
    assert "evals/reports/benchmark_report.md" in text
    assert "SKIPPED_NO_BACKEND" in text
    assert "MISALIGNED" in text
    citeable = []
    for line in text.splitlines():
        if "100%" not in line and "100.0%" not in line:
            continue
        lowered = line.lower()
        if any(
            token in lowered
            for token in (
                "do not cite",
                "not the canonical",
                "superseded",
                "originally printed",
                "previously appeared",
                "second 100%",
                "cri 100%",
                "l1/l2/l3 100%",
                "l3 4/4 or cri 100%",
            )
        ):
            continue
        citeable.append(line)
    assert citeable == [], f"citeable 100% remains in live_host report: {citeable}"


def test_primary_active_python_versions_exist_in_ci_matrix():
    """Any 'Primary Active' Python claim must be covered by the CI test matrix."""
    ci_versions = set()
    for job in (_CI.get("jobs") or {}).values():
        matrix = job.get("strategy", {}).get("matrix") or {}
        for pv in matrix.get("python-version", []) or []:
            ci_versions.add(str(pv))

    assert ci_versions, "CI test matrix must declare python-version entries"

    for line in _COMPAT.splitlines():
        if "Primary Active" in line:
            m = re.search(r"\*\*Python\s+(\d+\.\d+)\*\*", line)
            assert m, f"Unparseable Primary Active row: {line}"
            assert m.group(1) in ci_versions, (
                f"compatibility-matrix.md marks Python {m.group(1)} as 'Primary Active' but the CI "
                f"matrix only covers {sorted(ci_versions)}. Add it to ci.yml or downgrade the claim."
            )


def test_workflows_do_not_use_node20_checkout_or_setup_python_actions():
    """GitHub's Node 20 action runtime is retired; keep every workflow on v6."""
    stale: list[str] = []
    for workflow in sorted((_REPO_ROOT / ".github" / "workflows").glob("*.yml")):
        text = workflow.read_text(encoding="utf-8")
        if "actions/checkout@v4" in text or "actions/setup-python@v5" in text:
            stale.append(workflow.name)
    assert not stale, f"Node 20-era GitHub Actions remain in: {stale}"
