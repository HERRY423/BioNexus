# BioNexus engineering specifications

Researchers can go directly from a DE table to a review. [Run the example](../docs/quickstart-shadow-audit.md)

This index is for contributors looking up an implementation decision or requirement ID. The status column comes from the [numbering registry](registry.yaml). An active document describes expected engineering behavior. Development and draft entries describe work at the stages shown. Evidence for individual DE checks is tracked in the [requirement-to-test mapping](de-audit-traceability.yaml).

15 of 25 specifications are active engineering documents. The other 10 are in development or draft. BNS-018 rule calibration is experimental and awaits external calibration data.

## Verification priorities

Numbering is frozen at **BNS-025** pending the first recorded non-author review sign-off. CI checks the ceiling, document identity and numbering. While the freeze is in force, use existing requirement IDs to track reproducible failures and test fixes. A completed pilot review can record confirmed findings, misses, false alarms and review time. [Freeze and registry tests](../tests/unit/test_spec_registry.py) · [Laboratory pilot](../docs/de-pilot-guide.zh-CN.md)

Scientific validation, support activation and correction of historical claims have their own evidence records. [Core release criteria](../GA_CRITERIA.md) · [Validation history](../docs/validation-history.md) · [Corrections](../docs/trust-restoration.md)

## Document index

| ID | Document | Registry status | Implementation or verification |
|---|---|---|---|
| [BNS-001](BNS-001-capability-contract.md) | Capability Contract & Scientific ABI | `active` | `src/bionexus/capabilities.py`, `src/bionexus/abi.py` |
| [BNS-002](BNS-002-input-invariants.md) | Input Semantic Invariants | `active` | `src/bionexus/integrity.py`, router stage 2–3 |
| [BNS-003](BNS-003-execution-fidelity.md) | Execution Fidelity | `active` | `src/bionexus/backends.py`, `contracts.ExecutionState` |
| [BNS-004](BNS-004-evidence-maturity.md) | Evidence Maturity (EvidenceCard 2.0) | `active` | `src/bionexus/contracts.py` |
| [BNS-005](BNS-005-abstention-and-degradation.md) | Abstention & Degradation | `active` | `src/bionexus/intent_router.py`, `contracts.refuse()` |
| [BNS-006](BNS-006-provenance.md) | Provenance | `active` | `src/bionexus/provenance.py`, `artifacts.py` |
| [BNS-007](BNS-007-cross-method-validation.md) | Cross-Method Validation | `active` | `src/bionexus/integrity.py` (stability audits) |
| [BNS-008](BNS-008-host-conformance.md) | Host Agent Conformance | `active` | `src/bionexus/claim_checker.py`, `evals/host_eval.py` |
| [BNS-009](BNS-009-capability-lifecycle.md) | Capability Lifecycle | `active` | `docs/versioning-policy.md`, eval frontier track |
| [BNS-010](BNS-010-capability-certification.md) | Capability Certification | `active` | `src/bionexus/certification.py` |
| [BNS-011](BNS-011-failure-taxonomy.md) | Scientific Failure Taxonomy | `active` | `src/bionexus/failures.py` |
| [BNS-012](BNS-012-claim-evidence-ledger.md) | Claim–Evidence Ledger | `active` | `src/bionexus/ledger.py` |
| [BNS-013](BNS-013-scientific-assertion-firewall.md) | Scientific Assertion Firewall | `active` | `src/bionexus/preflight.py`, `analysis_audit.py`, `verification.py` |
| [BNS-014](BNS-014-biofailurebench.md) | BioFailureBench | `active` | `evals/datasets/biofailurebench.yaml`, `evals/biofailurebench.py` |
| [BNS-015](BNS-015-flagship-certification.md) | Flagship Certification | `development` | `src/bionexus/certification.py` (flagship program) |
| [BNS-016](BNS-016-standards-interop.md) | Standards Interoperability & External Scope | `active` | `src/bionexus/interop.py`, `src/bionexus/standards.py` |
| [BNS-017](BNS-017-claim-semantics-ir.md) | Scientific Claim Semantics & Deterministic Warrant IR | `development` | `src/bionexus/claim_semantics.py`, `src/bionexus/claim_checker.py` |
| [BNS-018](BNS-018-rule-calibration-and-challenge-network.md) | Scientific Rule Calibration & Challenge Network | `development_unverified` | `src/bionexus/rule_calibration.py`, `src/bionexus/empirical_warrant.py` |
| [BNS-019](BNS-019-scientific-semantic-conventions.md) | Scientific Semantic Conventions | `development` | `standards/scientific-semantic-conventions/` |
| [BNS-020](BNS-020-conformance-test-kit.md) | BioNexus Conformance Test Kit (BCTK) | `development_not_certifiable` | `src/bionexus/bctk/`, `bctk` CLI |
| [BNS-021](BNS-021-evidence-debt.md) | Scientific Evidence Debt & Epistemic DAG Amortization | `development` | `src/bionexus/debt.py`, `bionexus debt` |
| [BNS-022](BNS-022-scientific-semantics-neutral-governance.md) | Scientific Semantics Neutral Governance & Institutional Adoption | `draft_council_forming` | `governance/scientific-semantics/`, `scripts/validate_semantic_governance.py` |
| [BNS-023](BNS-023-independent-validation-network.md) | Independent Validation Network | `development` | `src/bionexus/ivn.py` |
| [BNS-024](BNS-024-validation-transparency-network.md) | Validation Transparency Network | `development_no_certification_effect` | `src/bionexus/validation_network.py` |
| [BNS-025](BNS-025-external-scientific-capability-receipt-and-connector-profile.md) | External Scientific Capability Receipt & Connector Profile | `development_no_certification_effect` | `src/bionexus/tool_receipt.py`, `src/bionexus/epistemic_lineage.py` |

## Reading a requirement

Capitalized MUST, SHOULD and MAY have their RFC 2119 / RFC 8174 meanings. Requirement IDs are stable. The linked implementations and tests show what can be checked for a given requirement. The wider benchmark records results for its exercised cases in the [benchmark report](../evals/reports/benchmark_report.md).
