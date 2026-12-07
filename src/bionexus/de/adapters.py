"""Resolve native DE export columns without inferring a fitted model from a header."""
from __future__ import annotations

import re
from typing import Any

import pandas as pd


def key(value: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value).strip().lower())


RESULT_ALIASES = {
    "gene": ("gene", "symbol", "gene_name", "gene_symbol", "names", "gene_id", "ensembl_id", "feature", "id", "row.names", "Unnamed: 0"),
    "pvalue": ("pvalue", "p_val", "pvals", "P.Value", "p"),
    "padj": ("p_adj.glb", "padj", "p_val_adj", "pvals_adj", "FDR", "qval", "qvalue", "adjusted_p_value", "FDR_BH", "adj.P.Val", "adj_p", "p.adjusted", "p_adj.loc"),
    "effect": ("log2FoldChange", "avg_log2FC", "logFC", "log2FC", "logfoldchanges", "lfc", "avg_logFC"),
}
ROLE_ALIASES = {
    "donor": ("donor", "donor_id", "donor_name", "patient", "patient_id", "subject", "subject_id", "individual", "individual_id", "participant_id", "mouse_id"),
    "condition": ("condition", "condition_id", "cytokine", "treatment", "treatment_group", "disease", "disease_status", "group", "group_id", "stim", "genotype", "phenotype", "status", "cohort"),
    "batch": ("batch", "batch_id", "batch_key", "sequencing_batch", "pool", "lane", "seq_run", "gem_group", "run"),
    "cell_type": ("cell_type", "cell_type_label", "celltype", "cell_type_annotation", "geo_cell_type", "cluster_id", "annotation", "seurat_clusters", "cluster", "leiden", "louvain", "cell_label", "lineage"),
}
FLAGS = {"donor": "--donor-col", "condition": "--condition-col", "batch": "--batch-col", "cell_type": "--cell-type-col"}


def result_columns(frame: pd.DataFrame) -> dict[str, str]:
    names = {key(c): c for c in frame.columns}
    return {role: next(names[key(a)] for a in aliases if key(a) in names)
            for role, aliases in RESULT_ALIASES.items() if any(key(a) in names for a in aliases)}


def export_format(frame: pd.DataFrame) -> str:
    names = {key(c) for c in frame.columns}
    if names & {"padjloc", "padjglb"}:
        return "muscat"
    if names & {"avglog2fc", "avglogfc"} or {"pct1", "pct2"} <= names:
        return "Seurat FindMarkers"
    if {"basemean", "log2foldchange"} <= names or {"lfcse", "log2foldchange"} <= names:
        return "DESeq2 / PyDESeq2"
    if "logfc" in names and names & {"logcpm", "lr", "f"}:
        return "edgeR"
    if {"names", "pvals"} <= names or {"logfoldchanges", "scores"} <= names:
        return "Scanpy rank_genes_groups"
    return "generic DE table"


def resolve_roles(frame: pd.DataFrame, overrides: dict, confirm: Any = None) -> tuple[dict, list[str]]:
    columns = list(frame.columns)
    mapping = {}
    notes = []
    for role, aliases in ROLE_ALIASES.items():
        candidates = [c for c in columns if key(c) in {key(a) for a in aliases}]
        selected = overrides.get(role)
        if selected is None and candidates:
            first = candidates[0]
            if all(frame[c].equals(frame[first]) for c in candidates[1:]):
                selected = first
        unconfirmed_units = []
        if role == "donor" and not candidates:
            unconfirmed_units = [col for col in columns if key(col) in {"replicateid", "sampleid", "origident"}]
        if confirm and not overrides.get(role):
            selected = confirm(role, columns, candidates or unconfirmed_units, selected)
        if selected is not None and selected not in columns:
            raise ValueError(f"{FLAGS[role]} {selected!r} does not exist. Available columns: {columns}")
        if selected is None:
            detail = f"ambiguous candidates {candidates}" if len(candidates) > 1 else "no confirmed column"
            if unconfirmed_units:
                detail = f"{unconfirmed_units} may identify technical replicates or samples. Confirm the biological donor"
            notes.append(f"{role}: {detail}. Set {FLAGS[role]} COLUMN from {columns}.")
        mapping[role] = selected
    if mapping["donor"] and mapping["donor"] == mapping["condition"]:
        raise ValueError("Donor and condition must identify distinct columns.")
    return mapping, notes
