# BioNexus

**Scientific reliability layer for AI-assisted biology.**

BioNexus reviews analysis artifacts and the scientific claims made from them. It checks explicit evidence requirements, identifies analytical risks, and makes unsupported inferences and unresolved uncertainty visible to researchers and AI hosts.

**Start with multi-donor single-cell differential expression (DE):** bring an existing results table, a sample sheet and the sentence you intend to report. Receive located findings, evidence gaps, suggested repairs and a review of the claim's supported scope.

[中文快速上手][quickstart] · [Measured results][benchmark] · [Product scope][scope] · [Optional host plugin][plugin]

## Try a review

Use **Python 3.10 or later**, preferably in a virtual environment. Install from this repository to use the workflow documented here:

```bash
git clone https://github.com/HERRY423/BioNexus.git
cd BioNexus
python -m pip install .
bionexus audit-de --demo --bundle review-demo
```

Open **`review-demo/REVIEW.md`**. The base package runs this synthetic example locally.

The example notebook contains a Wilcoxon call that compares cells by condition. Its sample sheet lists three donors per condition, but the call does not account for donor identity. If this call produced the supplied table, its ranking would not establish a difference across donors. The report locates the call and flags the missing adjusted P-value column.

**Expected result: `BLOCKER_DETECTED`, exit code `1`.** The example deliberately contains problems. Use a new bundle directory for each review.

## Review your own results

Start with the artifacts from your existing workflow:

```bash
bionexus audit-de --de-table de_results.csv --sample-sheet samples.csv --script analysis.ipynb --claim "GENE_X differs between conditions across donors." --bundle review-case-001
```

Supply the analysis script or notebook when available; omit `--script` otherwise. Include the exact proposed sentence so findings can be related to the intended claim. Ambiguous prose and claims beyond the implemented checks require human review.

| Existing workflow | Inputs the audit can read |
| --- | --- |
| Seurat | Native marker exports and metadata, including gene row names, effects and P-value columns |
| Scanpy | Exported ranking tables and metadata, or a ranked AnnData object through `--h5ad` |
| DESeq2 / PyDESeq2 | Native result tables and sample metadata; provide fitting records for model checks |
| edgeR / muscat | Result tables for the intended contrast and cell population, with sample metadata |

CSV, TSV and gzip-compressed tables are accepted. Add `--confirm-columns` for interactive confirmation, or specify fields such as `--donor-col patient_id --condition-col condition`. A sample identifier should only be used as a donor identifier after checking what it represents. AnnData input requires the optional `anndata` package.

Add `--execution execution.json` when a compatible execution record is available. A results table alone cannot establish the statistical unit or the model that produced it. See the [input and review guide][quickstart] and [execution-record compatibility][execution-records].

The audit reads the supplied inputs and writes a new review directory. Reports can include identifiers, claim text and code excerpts; review them before sharing.

### What you receive

| File | Purpose |
| --- | --- |
| `REVIEW.md` | Prioritized findings, locations, suggested checks or repairs, and draft Methods and Limitations |
| `audit-full.md` | The full audit, including individual checks and evidence gaps |
| `audit.json` | Structured results for programmatic use |
| `manifest.json` | Input fingerprints and report-file integrity information |
| `review.json` | A template for human adjudication, missed findings, false alerts and review time |

Review suggested repairs against the original analysis. Refitting requires the appropriate data and scientific backend; generating a repair template does not execute it. After making changes, create a new review bundle so the previous findings remain available.

### Interpreting the result

| Audit status | Meaning |
| --- | --- |
| `BLOCKER_DETECTED` | A blocking problem was detected in the supplied material |
| `NEEDS_REVISION` | An assessed condition or proposed claim needs revision |
| `NEEDS_DATA` | Required evidence is missing or could not be assessed |
| `NOT_ASSESSED` | The analysis has not been assessed |
| `ROBUST_PASS` | The audit's required artifact checks passed within their stated scope |

`audit-de` returns `0` for a passing audit and `1` for a non-passing result. Inspect the report or error message to distinguish a scientific finding, missing evidence and an input problem.

**`ROBUST_PASS` applies to the listed checks on supplied artifacts.** It does not establish that the original analysis ran as recorded, authenticate donor identities, or validate biological interpretation, population generalization or causality. Positive outputs retain an explicit evidence contract with `scientific_authorization=NONE`.

Before handing over a bundle, check its saved reports:

```bash
bionexus audit-de-verify review-case-001
```

A consistent bundle preserves the recorded audit outcome, including any blockers. This command checks report-file consistency; it does not rerun the analysis. See [bundle compatibility and verification][bundle-compatibility].

## The core idea: evidence defines the scope of a claim

Successful computation is one part of a scientific argument. The design, statistical unit, comparison, uncertainty and intended scope also matter. BioNexus makes those relationships explicit through three principles:

1. **Assess the claim against its prerequisites.** A number in a table, an association within an analyzed cohort, a population effect and a causal effect require different evidence. Where the checks permit it, retain a narrower statement when a stronger one lacks support.
2. **Keep uncertainty visible.** Missing evidence, conflicting records and a failed condition have different meanings. An unassessed prerequisite cannot be treated as a completed check.
3. **Separate evidence from intervention.** Shared `WarrantAssessment` and `PolicyDecision` contracts distinguish what evidence supports from whether a host allows work to continue. An override records a decision; it does not strengthen the evidence.

The [positive-output contract][positive-output] also separates conditional calculations based on declarations, checks of supplied artifacts and file-integrity verification. Each result must be interpreted with its basis and scope.

### Same results, different scientific support

The explicit `--claim-contract` development extension demonstrates this distinction with three synthetic packages containing **identical DE result tables**:

| Supporting material | Cohort-claim prerequisite result |
| --- | --- |
| A design that satisfies the implemented checks | `SATISFIED` |
| Condition completely confounded with batch | `UNSATISFIED` |
| Missing design matrix | `NOT_ASSESSED` |

These are engineering examples, with no DE refitting. Their purpose is to show how design and evidence coverage change the interpretation of the same numbers. The overall audit can still require additional evidence even when these particular prerequisites pass. See the [examples][claim-examples] and [claim-condition walkthrough][claim-conditions].

## Architecture and scope

The current DE review path operates on completed analysis artifacts:

```mermaid
flowchart TD
    A["Results, sample metadata and optional code or execution record"] --> B["Parse inputs and confirm field roles"]
    B --> C["Run DE rules and artifact-consistency checks"]
    D["Optional claim contract, alternative runs or selection history"] --> E["Run the corresponding development checks"]
    C --> F["Record findings, missing evidence and claim boundaries"]
    E --> F
    F --> G["Write review reports and machine-readable results"]
    G --> H["Researcher or host reviews the findings"]
    G --> I["Verify saved report integrity"]
```

| Component | Responsibility | Current boundary |
| --- | --- | --- |
| DE review core | Input adapters, analytical rules, artifact binding and review outputs | The focus of the frozen Core support proposal; activation remains pending |
| Development extensions | Structured claim prerequisites, alternative-analysis review and analysis-choice history | Explicitly enabled; outside the frozen support commitment |
| Shared evidence contracts | Evidence records, warrant assessments, deployment decisions and output semantics | Each interface declares its own evidence basis and support status |
| Broader claim and capability modules | Claim–evidence ledgers, routing, optional analysis backends and domain assessments | Separate development or experimental interfaces, outside the DE Core support proposal |
| Host integration | Skills and MCP interfaces for researcher and AI-host workflows | The host chooses tools, executes work and decides how to act on results |

The DE review does not require every broader module as a processing stage. Planner, memory, orchestration and compute remain responsibilities of the host or laboratory. See [module responsibilities and product boundaries][scope], the [reliability kernel][kernel] and the [specification index][specs].

### Development extensions

| Extension | What it adds | Important limit |
| --- | --- | --- |
| [Claim prerequisites][claim-conditions] | Binds a structured gene, cell population and contrast to artifacts; checks design, estimability, effect direction and reported uncertainty | Requires `--claim-contract`; population-transport and causal-identification prerequisites remain unassessed |
| [Alternative analyses][alternatives] | Reviews frozen donor-omission, method and filtering alternatives; retains failed and missing branches | Shared-data analyses are not independent replication; scientific admissibility still requires review |
| [Selection history][selection] | Reviews exported plans, result exposure, discarded branches and holdout use | Record consistency does not authenticate preregistration, completeness or real event timing |

These extensions inspect the supplied records and outputs. They do not establish that the original fitting occurred, recalculate every P value or confidence interval, or prove the biological claim. Their documentation defines the supported designs and remaining gaps.

## Measured evidence

The public DE benchmark runs an **installed wheel** on 23 frozen, developer-curated cases: 11 labeled problems, nine correct-analysis cases and three incomplete-evidence cases. It includes native exports, public-data analyses and deliberately introduced errors.

The [committed GitHub-hosted candidate report][hosted-report] records:

| Measurement | Result |
| --- | ---: |
| Labeled problems with all expected actionable rules detected | 11 / 11 |
| Correct-analysis cases receiving a high-impact or blocking alert | 0 / 9 |
| Incomplete-evidence cases correctly deferred | 3 / 3 |
| Median cold CLI time | 0.468 s |
| P95 cold CLI time | 0.505 s |

The [benchmark documentation][benchmark] provides inputs, per-case outcomes, the baseline comparison, scoring rules and reproduction commands. It also reports a separate control-only experiment on public donor counts illustrating how the statistical unit changes discoveries.

**Interpret these results within the benchmark's scope.** The cases share some data and code, and the scorer does not pass a natural-language `--claim`; these numbers do not measure general scientific-claim accuracy. Zero actionable alerts on nine correct cases does not establish a low external error rate. A correct export can still need additional execution evidence, so alert counts alone do not measure review burden.

Generalization to new laboratories, independently adjudicated scientific validity and net review benefit remain to be established. The [laboratory pilot guide][pilot] records missed findings, false alerts, human decisions and time costs, including unsuccessful reviews.

### Release and trust status

The [Core support scope][core-support] is frozen; **GA support is not activated**. Consult the [activation record][activation], [release criteria][release-criteria] and [maintenance policy][maintenance] for current commitments. A package version or an internal capability tier does not establish independent scientific validation.

Earlier independent-review, second-host and study-validation claims were withdrawn. Original material and corrections are preserved in the [trust-chain correction record][corrections]. These historical claims should not be used as evidence for the current product.

## Use with an AI host

BioNexus provides repository plugin manifests for Claude and Codex. The default skill surface focuses on the audit and its supporting workflows; broader reference packs have separate scope and status. See the [installation and migration guide][plugin] and [skills inventory][skills].

The MCP warrant preflight evaluates supplied declarations. It is separate from a full DE artifact review. An integration should invoke the appropriate review, preserve the evidence contract and limitations, and handle non-passing results explicitly. Installing a plugin alone does not enforce a boundary on every host action or final response. See [host acceptance][host-acceptance].

## Contribute evidence and counterexamples

Useful contributions include native-export compatibility cases, missed analytical problems, false alerts, valid claims that were unnecessarily restricted, and independently reviewed laboratory cases.

Include the rule or check ID, the intended claim, a minimal shareable example, the expected interpretation and a methodological source when challenging a scientific rule. Preserve the previous outcome when proposing a correction. Use the [contribution guide][contributing], [issue tracker][issues] or [scientific rule challenge form][rule-challenge]. Follow the [security policy][security] for sensitive reports.

## License

BioNexus is distributed under the [Apache License 2.0][license]. Source attribution and local modifications for shared reference material are documented in the [skills inventory][skills].

[quickstart]: https://github.com/HERRY423/BioNexus/blob/main/docs/quickstart-shadow-audit.md
[benchmark]: https://github.com/HERRY423/BioNexus/tree/main/evals/audit_de
[scope]: https://github.com/HERRY423/BioNexus/blob/main/docs/product-matrix.md
[plugin]: https://github.com/HERRY423/BioNexus/blob/main/docs/plugin-distribution.md
[execution-records]: https://github.com/HERRY423/BioNexus/blob/main/docs/de-execution-receipt-compatibility-v1.md
[bundle-compatibility]: https://github.com/HERRY423/BioNexus/blob/main/docs/de-bundle-compatibility.md
[positive-output]: https://github.com/HERRY423/BioNexus/blob/main/docs/positive-output-contract.zh-CN.md
[claim-examples]: https://github.com/HERRY423/BioNexus/tree/main/examples/de-claim-conditions
[claim-conditions]: https://github.com/HERRY423/BioNexus/blob/main/docs/executable-claim-conditions.zh-CN.md
[kernel]: https://github.com/HERRY423/BioNexus/blob/main/docs/reliability-kernel.md
[specs]: https://github.com/HERRY423/BioNexus/blob/main/spec/README.md
[alternatives]: https://github.com/HERRY423/BioNexus/blob/main/docs/de-alternative-analysis.zh-CN.md
[selection]: https://github.com/HERRY423/BioNexus/blob/main/docs/de-selection-history.zh-CN.md
[hosted-report]: https://github.com/HERRY423/BioNexus/blob/9055df9ee063c428a0a3236e8dccda254574a465/evals/audit_de/results/github-actions-47362271953.json
[pilot]: https://github.com/HERRY423/BioNexus/blob/main/docs/de-pilot-guide.zh-CN.md
[core-support]: https://github.com/HERRY423/BioNexus/blob/main/src/bionexus/data/core-support.v1.json
[activation]: https://github.com/HERRY423/BioNexus/blob/main/release/GA_ACTIVATION.json
[release-criteria]: https://github.com/HERRY423/BioNexus/blob/main/GA_CRITERIA.md
[maintenance]: https://github.com/HERRY423/BioNexus/blob/main/MAINTENANCE.md
[corrections]: https://github.com/HERRY423/BioNexus/blob/main/docs/trust-restoration.md
[skills]: https://github.com/HERRY423/BioNexus/blob/main/skills/README.md
[host-acceptance]: https://github.com/HERRY423/BioNexus/blob/main/docs/mcp-host-acceptance.zh-CN.md
[contributing]: https://github.com/HERRY423/BioNexus/blob/main/CONTRIBUTING.md
[issues]: https://github.com/HERRY423/BioNexus/issues
[rule-challenge]: https://github.com/HERRY423/BioNexus/blob/main/.github/ISSUE_TEMPLATE/1_scientific_rule_challenge.yml
[security]: https://github.com/HERRY423/BioNexus/blob/main/SECURITY.md
[license]: https://github.com/HERRY423/BioNexus/blob/main/LICENSE
