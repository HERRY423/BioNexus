# BioNexus

BioNexus reviews **multi-donor single-cell differential expression (DE)** before submission. Give it a DE results table, a sample sheet and the claim you want to make. It flags problems such as counting cells from the same donor as independent replicates, shows where to look and suggests what to check in your original analysis.

中文使用指南涵盖安装、伪重复示例和自己的数据。[第一次审阅](https://github.com/HERRY423/BioNexus/blob/main/docs/quickstart-shadow-audit.md)

## Try a review

From this repository's root, with Python 3.10 or later, run the following commands. The example runs locally with the base package.

```bash
python -m pip install .
bionexus audit-de --demo --bundle review-demo
```

Open **`review-demo/REVIEW.md`**. In the synthetic notebook, the first code cell runs a Wilcoxon test on cells grouped by condition. The sample sheet lists three donors per condition, but the call ignores donor identity. If this call produced the table, its ranking cannot support a difference across donors. The report points to the cell and suggests checking the model used for the comparison. It also flags that the table contains only unadjusted P values.

The example deliberately produces `BLOCKER_DETECTED` and exits with code **1**. Use a new bundle directory on each run.

## Review your own results

Use the DE table from your existing workflow, one sample sheet identifying donors and conditions, and the exact sentence you plan to report. Include the analysis script or notebook when available so the review can locate the test.

```bash
bionexus audit-de --de-table de_results.csv --sample-sheet samples.csv --script analysis.ipynb --claim "GENE_X differs between conditions across donors." --bundle review-case-001
```

Use native Seurat, Scanpy, DESeq2, PyDESeq2, edgeR or muscat exports. Add `--confirm-columns` to resolve donor and condition labels, or pass a ranked AnnData file with `--h5ad`. The report includes runnable repair templates and draft Methods and Limitations. A table of P values alone leaves the statistical unit unknown.

## What has been verified

The public DE benchmark runs the installed wheel on labeled errors, correct analyses and incomplete evidence. Its per-case results include missed findings, false alerts and cold CLI times. A separate control-only experiment measures false discoveries on real donor counts. Laboratory review time and adoption still need pilot measurements. [Benchmark and measured results](https://github.com/HERRY423/BioNexus/tree/main/evals/audit_de) · [Pilot guide](https://github.com/HERRY423/BioNexus/blob/main/docs/de-pilot-guide.zh-CN.md)

Earlier independent-review, second-host and study-validation claims were withdrawn. Core 1.0 support is still pending. [Correction record](https://github.com/HERRY423/BioNexus/blob/main/docs/trust-restoration.md) · [Release criteria](https://github.com/HERRY423/BioNexus/blob/main/GA_CRITERIA.md)

[Product scope and engineering references](https://github.com/HERRY423/BioNexus/blob/main/docs/product-matrix.md) · [Optional host plugin](https://github.com/HERRY423/BioNexus/blob/main/docs/plugin-distribution.md) · [Apache 2.0 license](https://github.com/HERRY423/BioNexus/blob/main/LICENSE)

[![CI](https://github.com/HERRY423/BioNexus/actions/workflows/ci.yml/badge.svg)](https://github.com/HERRY423/BioNexus/actions/workflows/ci.yml)
