# BioNexus product scope

**A researcher with completed multi-donor single-cell differential expression results can review a proposed manuscript claim.** Start with a results table and a sample sheet. Supply a notebook or an execution record when available. The report locates potential errors, explains missing evidence and suggests the next check. [First review](quickstart-shadow-audit.md)

| Research task | Entry point | What the result establishes |
|---|---|---|
| Review an analysis | `bionexus audit-de --bundle` | Findings about the supplied artifacts, including potential pseudoreplication and missing adjusted P values |
| Hand over a review | `bionexus audit-de-verify` | Whether the saved reports match the bundle manifest |
| Evaluate a laboratory pilot | `bionexus audit-de-summary` | Human-recorded findings, misses, false alarms and costs in the cases reviewed |

The first laboratory pilot measures whether reviewers find consequential mistakes and how much the review costs. Independent scientific validation and net benefit remain open. [Pilot protocol](de-pilot-guide.zh-CN.md) · [Corrections to historical evidence](trust-restoration.md)

## Implementation and support

**BioNexus Core** contains the audit engine and the report formats. The Core 1.0 support proposal identifies the specific commands, Python entry points and contracts in scope. Support activation is pending. [Frozen scope](../src/bionexus/data/core-support.v1.json) · [GA criteria](../GA_CRITERIA.md)

The **Capability Plane** holds optional analysis implementations. Its stable reference packs have maintained entry points for named tools. Its frontier reference packs are experimental and require opt-in. Both are separate from the DE review support commitment. Five reference packs contain material shared with Anthropic's Bio-Research plugin. Source, license and local modifications are documented in the [skills inventory](../skills/README.md).

Claude and Codex can install one BioNexus plugin through their repository manifests. Only the audit and its supporting skills are exposed by default. [Plugin installation and migration](plugin-distribution.md)

## Module mapping for contributors

| Responsibility | Implementation |
|---|---|
| Review a DE table, design and claim | `de_audit`, `de/` |
| Write a review, verify it and summarize pilot observations | `de_pilot`, `de_bundle` |
| Represent claims and evidence | `contracts`, `ledger`, `claim_checker` |
| Record provenance and exchange artifacts | `provenance`, `artifacts`, `interop` |
| Route existing analyses and report failures | `intent_router`, `failclosed`, `failures` |
| Diagnose backend identity conformance | `backend_conformance` |
| Track development evidence for capability certification | `certification`, `bctk/` |
| Exercise known failure cases in BioFailureBench | `evals/` |
| Test optional tools and adapters | `skills/`, `skill_runtime` |

The [engineering specification index](../spec/README.md) lists each document's current status. The existing numbering freeze gives priority to verification and independent review. For implementation details, see the [reliability kernel](reliability-kernel.md). DE extensions have separate walkthroughs for [claim prerequisites](executable-claim-conditions.zh-CN.md), [alternative analyses](de-alternative-analysis.zh-CN.md) and [analysis-choice history](de-selection-history.zh-CN.md).

For review of a specific scientific rule, the runtime registry defines `strong_effect_log2fc` and `effect_min_base_mean` for donor-level effect interpretation and `doublet_rate_advisory` for doublet screening. The scientific rule catalog cites these keys. [Runtime statistical thresholds](../src/bionexus/data/rule_registry.json) · [Rule catalog](../review/SCIENTIFIC_RULE_CATALOG.json)

## Non-goals

The host or the laboratory owns the planner, memory, multi-agent orchestration, chat UI, cloud workspace and compute service. A notebook replacement and an agent marketplace also fall outside BioNexus's scope.

## Capability freeze

Expansion into additional analytical domains is on hold. Pseudobulk DE, annotation evidence assessment and spatial inference have separate evidence tracks. Each has outstanding external validation requirements. [Core and capability release gates](releases/core-vs-capability-gates.md)
