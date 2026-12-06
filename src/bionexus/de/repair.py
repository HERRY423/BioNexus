"""Researcher-run repair templates for audit-de. Outputs always use a new file."""
from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from importlib import resources
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse

from bionexus.de.adapters import result_columns
from bionexus.de.parsers import _load_dataframe


def pseudobulk(args: argparse.Namespace) -> pd.DataFrame:
    from importlib import import_module

    import anndata as ad

    DeseqDataSet = import_module("pydeseq2.dds").DeseqDataSet
    DeseqStats = import_module("pydeseq2.ds").DeseqStats

    adata = ad.read_h5ad(args.h5ad)
    roles = {"donor": args.donor_col, "condition": args.condition_col, "cell_type": args.cell_type_col}
    if args.batch_col:
        roles["batch"] = args.batch_col
    if len(set(roles.values())) != len(roles):
        raise ValueError("Map donor, condition, cell type and batch to distinct columns.")
    obs = adata.obs[list(roles.values())].copy()
    obs.columns = list(roles)
    if args.test == args.reference:
        raise ValueError("Choose distinct test and reference conditions.")
    if obs.isna().any().any() or obs.astype(str).apply(lambda col: col.str.strip().eq("")).any().any():
        raise ValueError("Missing design labels. Resolve donor, condition, cell type and batch before fitting.")
    obs = obs.astype(str)
    selected = obs.cell_type.eq(args.cell_type) & obs.condition.isin([args.reference, args.test])
    obs = obs.loc[selected]
    if obs.empty or obs.condition.nunique() != 2:
        raise ValueError("Both contrast levels must occur in the selected cell type.")
    counts = adata.X if args.layer == "X" else adata.layers[args.layer]
    counts = sparse.csr_matrix(counts[selected.to_numpy()])
    values = counts.data
    if not (np.isfinite(values).all() and (values >= 0).all() and (values == np.floor(values)).all()):
        raise ValueError("The selected layer must contain finite nonnegative integer raw counts.")
    if not adata.var_names.is_unique:
        raise ValueError("Use unique gene identifiers for the count matrix.")
    samples = obs.groupby(["donor", "condition"], sort=True)
    groups = samples.ngroup().to_numpy()
    design = samples.size().reset_index()[["donor", "condition"]]
    donor_sets = [set(design.loc[design.condition == level, "donor"]) for level in (args.reference, args.test)]
    if min(map(len, donor_sets)) < 2:
        raise ValueError("Insufficient independent donors for a group comparison.")
    paired = donor_sets[0] == donor_sets[1]
    if not paired and donor_sets[0] & donor_sets[1]:
        raise ValueError("Partially paired design. Specify a study-specific model.")
    terms = ["donor"] if paired else []
    if args.batch_col:
        if samples.batch.nunique().max() > 1:
            raise ValueError("Multiple batches per donor-condition. Specify a study-specific aggregation and model.")
        design["batch"] = samples.batch.first().to_numpy()
        if design.batch.nunique() > 1:
            terms.append("batch")
    terms.append("condition")
    matrix = pd.get_dummies(design[terms], drop_first=True, dtype=float)
    matrix.insert(0, "intercept", 1.)
    if np.linalg.matrix_rank(matrix) != matrix.shape[1] or len(matrix) <= matrix.shape[1]:
        raise ValueError("Rank-deficient donor/batch/condition design. The proposed contrast is not estimable.")
    membership = sparse.csr_matrix((np.ones(len(obs), dtype=np.int64), (groups, np.arange(len(obs)))),
                                   shape=(len(design), len(obs)))
    summed = (membership @ counts.astype(np.int64)).toarray()
    if (summed.sum(axis=1) == 0).any():
        raise ValueError("A donor-condition library has no counts.")
    design.index = pd.Index([f"sample_{i}" for i in range(len(design))])
    frame = pd.DataFrame(summed, columns=adata.var_names, index=design.index)
    keep = (frame >= 10).sum(axis=0) >= min(map(len, donor_sets))
    if not keep.any():
        raise ValueError("No genes pass the prespecified abundance filter.")
    dds = DeseqDataSet(counts=frame.loc[:, keep], metadata=design, design="~ " + " + ".join(terms), n_cpus=1)
    dds.deseq2()
    stats = DeseqStats(dds, contrast=["condition", args.test, args.reference], n_cpus=1)
    stats.summary()
    return stats.results_df.rename_axis("gene").reset_index()


def adjust(frame: pd.DataFrame, complete_family: bool, recompute: bool = False) -> pd.DataFrame:
    columns = result_columns(frame)
    if not complete_family or "pvalue" not in columns or "gene" not in columns:
        raise ValueError("Supply one complete prespecified test family with gene IDs and raw P values.")
    genes = frame[columns["gene"]]
    if frame.empty or genes.isna().any() or genes.astype(str).str.strip().eq("").any() or not genes.is_unique:
        raise ValueError("Split contrasts and resolve missing or repeated gene IDs before correction.")
    if "padj" in columns and not recompute:
        raise ValueError("Adjusted P values already exist. Recover the method and full family before changing them.")
    probabilities = pd.to_numeric(frame[columns["pvalue"]], errors="raise")
    if not probabilities.between(0, 1).all() or probabilities.isna().any():
        raise ValueError("Resolve invalid or missing P values before correction.")
    pvalues = probabilities.to_numpy(dtype=float)
    order = np.argsort(pvalues, kind="stable")
    ranked = pvalues[order] * len(order) / np.arange(1, len(order) + 1)
    adjusted = np.empty(len(order))
    adjusted[order] = np.minimum(1, np.minimum.accumulate(ranked[::-1])[::-1])
    if recompute and "padj" in columns:
        if "bh_full_family" in frame:
            raise ValueError("A bh_full_family column already exists.")
        return frame.assign(bh_full_family=adjusted)
    return frame.assign(padj=adjusted)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    fit = commands.add_parser("pseudobulk", help="Fit one donor-aware, two-condition PyDESeq2 contrast (0.5+)")
    for arg in ("h5ad", "layer", "donor-col", "condition-col", "cell-type-col", "cell-type", "test", "reference", "out"):
        fit.add_argument("--" + arg, required=True)
    fit.add_argument("--batch-col")
    seurat = commands.add_parser("seurat", help="Fit a donor-aware edgeR contrast using an original Seurat RNA counts object")
    for arg in ("rds", "donor-col", "condition-col", "cell-type-col", "cell-type", "reference", "test", "out"):
        seurat.add_argument("--" + arg, required=True)
    seurat.add_argument("--batch-col", default="")
    seurat.add_argument("--rscript", default="Rscript")
    bh = commands.add_parser("adjust", help="BH correction over one complete test family")
    bh.add_argument("table")
    bh.add_argument("--complete-family", action="store_true")
    bh.add_argument("--recompute", action="store_true", help="Preserve existing adjustments and append a new full-family BH column")
    bh.add_argument("--out", required=True)
    design = commands.add_parser("design", help="Inspect unique donors and batch-by-condition counts")
    design.add_argument("table")
    design.add_argument("--donor-col", required=True)
    design.add_argument("--condition-col", required=True)
    design.add_argument("--batch-col")
    inspect = commands.add_parser("table", help="Inspect DE columns, missing values, probability ranges and a gene")
    inspect.add_argument("table")
    inspect.add_argument("--gene")
    args = parser.parse_args()
    if args.command in ("design", "table"):
        if args.command == "design" and args.table.lower().endswith(".h5ad"):
            import anndata as ad
            cells = ad.read_h5ad(args.table, backed="r")
            try:
                frame = cells.obs.copy()
            finally:
                cells.file.close()
        else:
            frame = _load_dataframe(args.table, metadata=args.command == "design")
        if args.command == "design":
            print(frame.groupby(args.condition_col, dropna=False)[args.donor_col].nunique())
            if args.batch_col:
                print(pd.crosstab(frame[args.batch_col], frame[args.condition_col], dropna=False))
        else:
            columns = result_columns(frame)
            print(columns)
            if args.gene:
                print(frame[frame[columns["gene"]].astype(str) == args.gene].to_string(index=False))
            else:
                for role in ("pvalue", "padj", "effect"):
                    if role in columns:
                        values = pd.to_numeric(frame[columns[role]], errors="coerce")
                        print(role, "min", values.min(), "max", values.max(), "missing", values.isna().sum())
        return
    dest = Path(args.out)
    if dest.exists():
        parser.error(f"Choose a new output file: {dest}")
    if args.command == "seurat":
        resource = resources.files("bionexus").joinpath("data").joinpath("de_refit_seurat.R")
        with resources.as_file(resource) as script, tempfile.TemporaryDirectory() as folder:
            export = Path(folder, "result.csv")
            subprocess.run([args.rscript, str(script), args.rds, args.donor_col, args.condition_col, args.cell_type_col,
                            args.cell_type, args.reference, args.test, args.batch_col, str(export)], check=True)
            with export.open("rb") as source, dest.open("xb") as target:
                shutil.copyfileobj(source, target)
        return
    results = pseudobulk(args) if args.command == "pseudobulk" else adjust(_load_dataframe(args.table), args.complete_family, args.recompute)
    with dest.open("x", encoding="utf-8", newline="") as stream:
        results.to_csv(stream, index=False)


if __name__ == "__main__":
    main()
