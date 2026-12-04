"""Attach runnable next steps and evidence-bounded manuscript language to each finding."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from bionexus.de.models import DEFinding, FindingCategory


def guidance(finding: DEFinding, cohort: dict, roles: dict, h5ad: Any, table: Any, samples: Any, source: str = "",
             selected_cell_type: str = "CELL_TYPE", reference: str = "REFERENCE", test: str = "TEST") -> dict:
    import shlex

    def path(value: Any, example: str) -> str:
        return str(value) if isinstance(value, (str, Path)) else example

    donor = roles.get("donor", "donor")
    condition = roles.get("condition", "condition")
    cell_type = roles.get("cell_type", "cell_type")
    evidence = finding.evidence_data or {}
    conditions = evidence.get("donors_by_condition") or cohort.get("conditions", {})
    sizes = ", ".join(f"{group} (n={n})" for group, n in conditions.items())
    methods = (f"The supplied annotations identified {cohort['n_donors']} distinct donors."
               if cohort.get("n_donors") else "Donor-level replication could not be established from the supplied annotations.")
    if sizes:
        stratum = evidence.get("cell_type")
        scope = f" in {stratum}" if stratum else " across the assessed strata"
        methods += f" Minimum eligible donor counts by condition{scope} were {sizes}."
    limitation = "The evidence supplied for this result is insufficient to support the proposed inference."
    action = "Inspect the full output and resolve the reported discrepancy in the original analysis."
    cmd = ["table", path(table, "results.csv")]
    category, rule = finding.category, finding.rule_id
    if category == FindingCategory.DONOR_REPLICATES or rule in ("BFA-004", "BFA-012", "BFA-013c", "BFA-013d", "BFA-013e"):
        cmd = ["design", path(samples, path(h5ad, "samples.csv")), "--donor-col", donor, "--condition-col", condition]
        if "batch" in roles:
            cmd += ["--batch-col", roles["batch"]]
        action = "Verify the sample register and design before fitting."
        limitation = ("Condition was confounded with technical batch. Their separate contributions cannot be estimated from this design."
                      if rule == "BFA-004" else "Biological replication is limited or incompletely documented. Differences are described within this cohort and require replication in additional donors.")
        if rule == "BFA-004" and evidence.get("estimable") is True:
            limitation = ("The condition contrast was estimable, but the fitted design had limited residual biological degrees of freedom."
                          if evidence.get("residual_df", 0) < 2 else
                          "Condition and batch were unevenly distributed. The estimated effect may depend on batch adjustment.")
        if category == FindingCategory.DONOR_REPLICATES and conditions and rule in ("BFA-001", "BFA-001b"):
            smallest = min(conditions.values())
            limitation = (f"The least replicated condition included {smallest} independent donor"
                          + ("s." if smallest != 1 else ".")
                          + " Between-donor variability is poorly characterized. We present these differences as exploratory observations within this cohort.")
    elif category in (FindingCategory.PSEUDOREPLICATION, FindingCategory.DONOR_IMBALANCE, FindingCategory.INPUT_COUNT_TYPE):
        cmd = ["pseudobulk", "--h5ad", path(h5ad, "cells.h5ad"), "--layer", "counts", "--donor-col", donor,
               "--condition-col", condition, "--cell-type-col", cell_type, "--cell-type", selected_cell_type,
               "--reference", reference, "--test", test, "--out", "donor_de.csv"]
        if roles.get("batch"):
            cmd += ["--batch-col", roles["batch"]]
        action = "For a refit, substitute the raw-count layer, cell type and planned contrast levels. Install anndata and PyDESeq2 0.5.x."
        if "Seurat" in source or "FindMarkers" in str((finding.evidence_data or {}).get("code", "")):
            cmd = ["seurat", "--rds", "cells.rds", "--donor-col", donor, "--condition-col", condition,
                   "--cell-type-col", cell_type, "--cell-type", selected_cell_type, "--reference", reference,
                   "--test", test, "--out", "donor_de.csv"]
            if roles.get("batch"):
                cmd += ["--batch-col", roles["batch"]]
            action = "Save the original Seurat RNA counts object with saveRDS(obj, 'cells.rds'). Supply the planned contrast and cell type. This template uses R, SeuratObject v5 and edgeR."
        limitation = "The supplied evidence does not establish that within-donor correlation was accounted for. Cell-level rankings are interpreted descriptively."
        if rule == "BFA-001c":
            cmd = ["table", path(table, "results.csv")]
            action = "Inspect the reported values and reconcile the experimental unit with the original fit."
            limitation = "The magnitude of a P value alone does not establish the experimental unit or effect size. The design and effect estimates require review."
    elif rule in ("BFA-003", "BFA-FAMILY"):
        cmd = ["adjust", path(table, "results.csv"), "--complete-family", "--out", "full_family_bh.csv"]
        if rule == "BFA-FAMILY":
            cmd = ["adjust", "complete_unselected_results.csv", "--complete-family", "--recompute", "--out", "full_family_bh.csv"]
        action = "First recover every tested gene for one prespecified contrast, including nonsignificant rows. Use BH only if appropriate for that family."
        limitation = "Multiplicity control across the full prespecified testing family could not be verified; these results are exploratory."
    elif rule == "BFA-FILTER":
        return {"action": "Run in the original edgeR analysis with sample-level y and its design matrix.",
                "command": "keep <- edgeR::filterByExpr(y, design=design)\ny <- y[keep, , keep.lib.sizes=FALSE]\ny <- edgeR::calcNormFactors(y)\ny <- edgeR::estimateDisp(y, design)\nfit <- edgeR::glmQLFit(y, design)",
                "language": "r", "methods": methods,
                "limitations": "The reported test set did not follow the intended expression filter. Results require reassessment using the prespecified gene set."}
    elif rule == "BFA-013a":
        action = "Compute the digest on the original export and compare it with the record made during fitting."
        return {"action": action, "command": shlex.join(["python", "-m", "bionexus.de.repair", "table", path(table, "results.csv")]),
                "python": "import hashlib\nfrom pathlib import Path\nprint(hashlib.sha256(Path(" + repr(path(table, "results.csv")) + ").read_bytes()).hexdigest())",
                "methods": methods, "limitations": "The reported output could not be linked to its original fitting record."}
    elif rule == "BFA-003b":
        action = "Review the minimum adjusted value and the number of missing tests against the prespecified threshold."
        limitation = "No estimable adjusted P value passed the prespecified threshold in this export. Gene-level differences remain exploratory."
    elif rule == "BFA-003d":
        action = "Check the raw and adjusted columns against the fitted object's complete test family and documented adjustment method."
        limitation = "The reported raw and adjusted probabilities were inconsistent with the declared testing procedure. Significance requires reconciliation with the original fit."
    elif rule == "BFA-003c":
        action = "Check the probability range, then re-export the affected column from the fitted object. Values outside [0,1] cannot be repaired by clipping."
        limitation = "Probability values in this export were outside their mathematical range. Significance claims require verification against the fitted results."
    elif rule == "BFA-011":
        action = "Compare the effect estimates with the original study design and describe the observed association."
        limitation = "This observational contrast describes an association within the sampled cohort. A causal interpretation requires additional experimental evidence."
    elif rule.startswith(("BFA-014", "BFA-015")):
        gene = (finding.evidence_data or {}).get("gene")
        if gene:
            cmd += ["--gene", str(gene)]
        limitation = "Gene identity, contrast direction and adjusted significance must be reconciled with the exported results before making a gene-specific claim."
    return {"action": action, "command": shlex.join(["python", "-m", "bionexus.de.repair", *cmd]),
            "methods": methods, "limitations": limitation}
