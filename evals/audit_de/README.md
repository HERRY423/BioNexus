# BioFailureBench for single-cell differential expression

The DE profile runs the installed `bionexus audit-de` on native exports. It asks whether the linter catches the specified statistical problem, alerts on a correct analysis, or appropriately asks for missing evidence. All inputs needed for scoring are in the repository. [Frozen cases](cases.tsv) · [Input digests](inputs.sha256.json) · [Scoring protocol](protocol.json)

## Measured lint performance

| Installed wheel | Expected rules detected | Correct analyses with an actionable alert | Incomplete-evidence cases correctly deferred | Cold median | Cold P95 | Gate |
|---|---:|---:|---:|---:|---:|---|
| 1.0.0, local candidate | 11/11 (100%) | 0/9 (0%) | 3/3 | 1.660 s | 4.731 s | PASS |
| 1.0.0, GitHub-hosted Ubuntu runner | 11/11 (100%) | 0/9 (0%) | 3/3 | 0.468 s | 0.505 s | PASS |
| 1.0.0rc9 at the public main baseline | 6/11 (54.5%) | 1/9 (11.1%) | 1/3 | 1.417 s | 2.983 s | FAIL |

The local baseline and candidate were scored on the same frozen files, interpreter and dependencies. The comparison wheel was built directly from the public main commit immediately before this change. It missed both Seurat condition comparisons and three selection/filtering errors. Its false alert was an extreme P value from a correctly fitted donor-paired public analysis. Two ambiguous donor designs received an incorrect evidence status. [Pinned baseline source](https://github.com/HERRY423/BioNexus/tree/9ac068153f0ae4e49c9982eac9295273cf9ef037) · [Baseline outcomes](results/baseline-rc9.json) · [Candidate outcomes](results/candidate-1.0.0.json)

GitHub Actions also built and scored its own wheel on Ubuntu. We retrieved the hosted report and wheel, verified its recorded wheel digest and compared all 23 input fingerprints and verdicts. They matched the local run case by case. The ZIP container hashes differ, while the inventory and uncompressed bytes of every wheel member match. All runtimes are wall clock and depend on runner load. [Hosted job](https://github.com/HERRY423/BioNexus/actions/runs/47362271953/job/145142699477) · [Permanent hosted JSON](results/github-actions-47362271953.json)

A positive requires every expected rule at `BLOCKER` or `HIGH_IMPACT`. Any finding at either severity on a negative is a false alert. Each labeled case names a check that must have read and assessed the relevant evidence. A correct export may still lack its fitting receipt. The three deliberately ambiguous inputs require an explicit missing-evidence check, zero actionable alerts and a withheld overall pass. The scorer launches one new CLI process per case and measures wall time including startup and file I/O. P95 uses nearest rank. It verifies the candidate wheel payload against the installed files. Each JSON report includes every verdict, duration, file digest, software version and scoring digest. [Scorer](benchmark.py)

The thresholds fixed before scoring are recall ≥90%, false-positive rate ≤5%, and cold P95 ≤15 seconds. Crashes, parse failures, unassessed labeled cases and incorrect abstentions fail the run. These labels are public and developer-curated. With only nine negatives, zero observed false alerts still gives a two-sided Wilson 95% upper bound of about 30% under an independent-binomial model. Cases share data and code. Linter performance on new laboratories, scripts and disease cohorts needs separate evidence.

### Paired DE fit on the Kang cohort

The separate GSE96583 benchmark refits 16 pseudobulk libraries from eight paired donors and 13,487 cells. It measures how many of the top 100 genes by adjusted P value belong to a 504-gene published IFN-response reference set. Its preset floor is 50/100. A local fit with PyDESeq2 0.5.4, NumPy 2.5.4 and SciPy 1.18.1 reached 50/100. Hosted Ubuntu and Windows runs observed 49/100, below the floor. The individual gene rankings and the reference membership measure a different outcome from the 23 lint verdicts above. [Ubuntu run](https://github.com/HERRY423/BioNexus/actions/runs/47662640771/job/146123598560) · [Windows run](https://github.com/HERRY423/BioNexus/actions/runs/47826163237/job/146653354180) · [Dataset and reference set](../../data/flagship/kang2018_pbmc_ifnb/)

The stress report records reference overlap, the fitted donor-paired formula and the allowed claim separately. In this eight-donor fit the planning model allows a descriptive conclusion. The donor-count sweep includes a hypothetical 24-donor-per-arm control to exercise the well-powered branch. This control measures a policy decision. [Stress runner](../pseudobulk_stress_test.py)

Two fresh fits on the same Linux machine held the data, design and numerical dependencies fixed. PyDESeq2 0.5.4 reached 50/100 and 0.7.0 reached 49/100. Their top lists shared 99 genes. LY6E, a member of the reference set, left the top 100 and STOM entered. The adjusted P values on either side of rank 100 were distinct in both fits. [Both ranked lists, input hashes, dependency versions and cutoff values](results/kang-paired-backend-sensitivity.json)

To repeat each fit, use the common package versions in the comparison record with the corresponding PyDESeq2 version. Run the following from the repository root in each environment.

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 LOKY_MAX_CPU_COUNT=2 python - <<'PY'
from evals.pseudobulk_stress_test import load_gse96583_data, test_dim1_public_reference

result = test_dim1_public_reference(*load_gse96583_data())
print(result["genes_with_published_support"], result["ranked_genes_compared"])
print(result["ranked_gene_ids"])
PY
```

## Where the examples came from

- **Published counterexample.** The Seurat differential-expression vignette demonstrates a cell-level condition comparison and explicitly explains the false-discovery risk from shared donors. The snippets preserve that call and the separate descriptive cell-type marker contrast. [Authors' condition comparison](https://github.com/satijalab/seurat/blob/680b3bb153f67205324e842231a52c4c4dc63426/vignettes/de_vignette.Rmd#L138-L145) · [Descriptive comparison](https://github.com/satijalab/seurat/blob/680b3bb153f67205324e842231a52c4c4dc63426/vignettes/de_vignette.Rmd#L52-L55)
- **Executed analyses on public human counts.** Kang PBMCs provide Scanpy and Seurat condition rankings, PyDESeq2 null and native R donor-level DESeq2, edgeR and muscat fits. A second cohort provides a paired PyDESeq2 fit across 12 Parse donors, with 24 aggregate libraries covering 725,031 cells. Execution receipts bind the two PyDESeq2 tables to their metadata. [Kang GSE96583](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE96583) · [Parse source revision](https://huggingface.co/datasets/slaf-project/Parse-10M/tree/93001c6a5b9db71ebe4237025c2a5c540e1d3674) · [Parse extraction](../../data/independent/parse10m_pbmc_ifnb_natural_v1/EXTRACTION_MANIFEST.json)
- **Deliberately introduced errors and controls.** We ran edgeR fits after ignoring or inverting an expression filter and compared them with a correctly filtered quasi-likelihood fit. R scripts apply BH after selecting on the same P values and across the original full family. Additional paired contrasts cover confounded and crossed batches, one and two donors per condition, missing FDR, invalid probabilities and ambiguous identifiers. The manifest marks each intervention. Only the cited Seurat teaching example is attributed to a published author's demonstration. [R generators](rebuild_r.py) · [muscat reference workflow](https://github.com/HelenaLC/muscat/blob/e8a1bfae44fb9a3397452217c040eda0b7c25c8e/vignettes/analysis.Rmd)

## Public-count null experiment

Following the control-only donor relabeling strategy in Squair et al., we restricted GSE96583 to 2,155 unstimulated CD14+ monocytes from eight donors. We selected 512 genes by a fixed hash among genes detected in at least 20 cells, before looking at contrasts. We enumerated every distinct four-versus-four donor split, counting reversed labels once. Cell-level two-sided Wilcoxon rank-sum tests used normalized log counts, tie and continuity correction. Donor-level tests used differences in mean donor log-CPM and the full two-sided permutation distribution over 70 labelings. We adjusted the same 512 P values by BH within each split. [Squair et al., Nature Communications 2021](https://doi.org/10.1038/s41467-021-25960-2) · [Authors' control-only analysis](https://github.com/neurorestore/DE-analysis/tree/167f55a5bff09f23cfd5b535763e13db2bc278b3/R/analysis/control_only) · [Our reconstruction](rebuild.py)

| Arbitrarily labeled control groups | Unique splits | Cell-level BH <0.05 discoveries | Donor-exact BH <0.05 discoveries |
|---|---:|---:|---:|
| 4 vs 4 donors, 2,155 cells | 35 | 3–35 per split, median 17 | 0 in all 35 |
| 2 vs 2 donors, 1,148 cells from the first four donor IDs in lexical order | 3 | 16, 22 and 32 | 0 in all 3 |

The null here is the absence of an assigned biological treatment difference. All splits reuse one cohort. The minimum attainable two-sided donor P values are 2/70 and 2/6. Zero donor discoveries reflects this limited resolution as well as the observed data. This experiment illustrates the impact of the statistical unit on discoveries. Linter false-positive rate above counts flagged *analyses*. [Every 4:4 split](fixtures/null-splits.csv) · [Every 2:2 split](fixtures/null-two-per-group.csv)

## Repeat a wheel score

From a repository checkout under Python 3.12, use a new report path.

```bash
python -m pip install build
SOURCE_DATE_EPOCH=1704067200 python -m build --wheel
python -m venv .venv-de-bench
.venv-de-bench/bin/python -m pip install dist/*.whl 'anndata==0.12.6'
.venv-de-bench/bin/python -I evals/audit_de/benchmark.py --wheel dist/*.whl --out audit-de-local.json
```

The PR job repeats the score on the hosted runner and retains its tested wheel and JSON together as the `audit-de-wheel-and-benchmark` artifact. To reproduce the comparison, build the pinned baseline checkout with the same build command and use the current scorer on the installed baseline wheel. [CI workflow](../../.github/workflows/ci.yml)

The ordinary score needs neither R nor a fresh biological fit. To regenerate the native inputs, install the recorded scientific versions in a separate environment and target a new directory. The scripts verify the raw H5AD input digests before generating files. The edgeR fixtures used R 4.4.3 and edgeR 4.4.0. Seurat 5.3.0, DESeq2 1.42.0 and muscat 1.16.0 ran on R 4.3.3 with edgeR 4.0.16. The Python generators used Scanpy 1.12.4 and PyDESeq2 0.5.4.

```bash
python -m pip install -r evals/audit_de/requirements-rebuild.txt
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1 python evals/audit_de/rebuild.py --out regenerated
python evals/audit_de/rebuild_r.py --data regenerated --producers edgeR --rscript /path/to/R-4.4/bin/Rscript
python evals/audit_de/rebuild_r.py --data regenerated --producers Seurat DESeq2 muscat --rscript /path/to/R-4.3/bin/Rscript
```

The short excerpts from the Seurat vignette and the pre-existing public paired export are fixed source inputs. Across different operating systems or package versions, compare model estimates numerically. Repeating the distribution score uses the committed case bytes. [Release procedure](../../RELEASE.md)

## Non-author cases

| Case source | Expected rules detected | Correct controls with an actionable alert | Correct deferrals |
|---|---:|---:|---:|
| Developer-curated release profile | 11/11 | 0/9 | 3/3 |
| Verified non-author submissions | Unmeasured (0 cases) | Unmeasured (0 cases) | Unmeasured (0 cases) |

Both tracks use the same installed wheel, input adapters, severity threshold and case scorer. CI saves the release results in `audit-de-benchmark.json` and the two tracks in `audit-de-tracks.json`. Each track reports counts, rates and denominators by failure family. For example, the hosted developer run detected all three pseudoreplication positives and alerted on none of its three correct controls. Multiplicity and invalid probabilities each have one positive and zero negative controls, so their family-specific false-positive rates are unavailable. These endpoints concern actionable lint findings. The DE cohort study separately measures whether human reviewers retain valid conclusions and how much time they spend. [Hosted case-level results](results/github-actions-47362271953.json) · [Human review study](../../docs/external-gain-and-correctable-governance.zh-CN.md)

**Submit a case.** A researcher can start with an anonymized, redistributable example and its methodological rationale. Misses, correct controls, challenged findings and incomplete inputs are welcome. The public intake form accepts a source link. [Open the DE case form](https://github.com/HERRY423/BioNexus/issues/new?template=9_external_de_case.yml)

For inclusion in the measured track, the case-contributing researcher records their interpretation before viewing the linter output. Use the existing two-phase non-author review for capability `scrna.pseudobulk_de` and subject `BNS-014/audit-de/<case_id>`. The following fields extend its two locked JSON files. [Blinded review guide and templates](../../review/external-review/) · [Non-author review form](https://github.com/HERRY423/BioNexus/issues/new?template=7_ivn_reviewer_attestation.yml)

| Locked file | Benchmark fields |
|---|---|
| Blinded packet | `case_id`, `submitted_by` (the reviewer's ID), `source` (public source or accession) and `inputs`. Each supplied role (`table`, `metadata`, `script`, `h5ad` or `execution`) maps to a repository-relative `path` and the file's `sha256`. |
| Pre-output assessment | The same `case_id`, `reviewer_id`, `blinded_packet_sha256` and `system_outputs_seen: false`. Set `family`, target `check`, and `label` to `positive`, `negative` or `unknown`. A positive lists every required rule ID in the `expected` array. For the other two labels use `[]`. A contributor who also assesses evidence maturity may include `expected_maturity` from `ConclusionMaturity`. |

The scorer checks the verified review receipt, contributor identity against the project's author roster, the two locked files and the bytes of each audit input. It rejects duplicate case IDs and repeated input payloads, including renamed copies of developer cases. Pending or withdrawn submissions retain their exclusion reason. Agreement with a submitted label describes that case. For a precommitted maturity label, the report compares the expected category with the actual `audit.json` field `evidence_assessment.evidence_maturity`. It retains missing outputs and publishes a table of expected and observed labels. With zero labeled cases agreement is undefined. This measures categorical agreement on the reviewed cases. Probabilistic calibration and generalization to other laboratories remain unmeasured.

From the repository root, use the Python environment containing the installed candidate wheel. Both output paths must be new.

```bash
python -m evals.audit_de.review_tracks --wheel dist/*.whl --benchmark-out results/de-release.json --out results/de-tracks.json
```
