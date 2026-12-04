---
name: start
description: Start a pre-submission review of completed multi-donor single-cell differential expression results. Show the demo or review a DE table, sample sheet and proposed claim.
---

# Start a DE review

For an example, run `bionexus audit-de --demo --bundle review-demo` with a new directory name. Open `REVIEW.md`. The synthetic notebook compares cells across conditions without modelling donors, so the audit returns 1.

For a researcher's own results, use the [single-cell DE audit](../single-cell-de-audit/SKILL.md). Start with their existing results table, donor and condition columns, and the exact manuscript sentence. Include the notebook or execution record when supplied. Show the finding, where it came from and what the researcher can check next.

Two supporting skills handle [artifact provenance](../provenance-and-audit/SKILL.md) and [evidence supplied by other tools](../external-evidence-audit/SKILL.md). If the researcher explicitly requests an analysis pipeline, consult the [reference pack inventory](../README.md) and check its dependencies with `python scripts/doctor.py`.
