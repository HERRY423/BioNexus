"""Recreate native R exports and deterministic design counterexamples from measured inputs."""
from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

import anndata as ad
import numpy as np
import pandas as pd
from rebuild import KANG, ROOT, SOURCES, digest, select
from scipy import sparse

HERE = Path(__file__).resolve().parent


def build(data, rscript, producers):
    assert digest(ROOT / KANG) == SOURCES[KANG]
    a = ad.read_h5ad(ROOT / KANG)
    a = a[a.obs.geo_cell_type == "CD14+ Monocytes"].copy()
    x = sparse.csr_matrix(a.X)
    expressed = np.asarray((x > 0).sum(axis=0)).ravel() >= 20
    genes = sorted(select(a.var_names, expressed) + select(a.var_names, ~expressed, 128))
    counts = pd.DataFrame(x[:, genes].toarray().T.astype(int), index=a.var_names[genes], columns=a.obs_names)
    meta = a.obs[["donor", "condition"]].astype(str)
    meta["cell_type"] = "CD14"
    meta["sample_id"] = meta.donor + "_" + meta.condition
    design = meta.drop_duplicates("sample_id").set_index("sample_id")[["donor", "condition"]].sort_index()
    pseudobulk = counts.T.groupby(meta.sample_id).sum().loc[design.index].T
    design.to_csv(data / "kang-paired-design.csv")
    null = ad.read_h5ad(data / "kang-cell-wilcoxon.h5ad")
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        unaggregated = tmp / "cells.csv"
        sheet = tmp / "meta.csv"
        pb = tmp / "pseudobulk.csv"
        pseudobulk.to_csv(pb)
        null.obs.to_csv(sheet)
        pd.DataFrame(null.layers["counts"].toarray().T, index=null.var_names, columns=null.obs_names).to_csv(unaggregated)

        def run(script, *args):
            subprocess.run([rscript, str(script), *map(str, args)], check=True)

        if "edgeR" in producers:
            for variant, replacement in (("inverse", "y <- y[!keep, , keep.lib.sizes=FALSE]"),
                                         ("unused", "y <- estimateDisp(y, design)")):
                text = (HERE / "edger_filter.R").read_text()
                text = text.replace("y <- y[keep, , keep.lib.sizes=FALSE]", replacement)
                script = data / f"edger-{variant}.R"
                script.write_text(text)
                run(script, pb, data / "kang-paired-design.csv", data / f"edger-{variant}.csv")
            run(HERE / "edger_filter.R", pb, data / "kang-paired-design.csv", data / "edger.csv")
        for script in ("double_use", "full_family"):
            run(HERE / f"{script}.R", data / "kang-null-de.csv", data / f"{script}.csv")
        if "Seurat" in producers:
            run(HERE / "seurat.R", unaggregated, sheet, data)
        if "DESeq2" in producers:
            run(HERE / "deseq2.R", pb, data / "kang-paired-design.csv", data / "deseq2.csv")
        meta.to_csv(sheet)
        counts.to_csv(unaggregated)
        if "muscat" in producers:
            run(HERE / "muscat.R", unaggregated, sheet, data / "muscat.csv")

    # Design-only cases state the introduced change; no old fitted table is attached.
    d = design.reset_index()
    d.assign(batch=d.condition).to_csv(data / "confounded.csv", index=False)
    d.assign(batch=d.donor).to_csv(data / "crossed.csv", index=False)
    for n in (1, 2):
        selected = sorted(d.donor.unique())[:n]
        d[d.donor.isin(selected)].to_csv(data / f"small-{n}.csv", index=False)
    d.drop(columns="donor").to_csv(data / "unconfirmed-sample.csv", index=False)
    d.assign(patient_id=d.sample_id).to_csv(data / "ambiguous.csv", index=False)
    full = pd.read_csv(data / "parse-paired-de.csv")
    full.drop(columns="padj").to_csv(data / "missing-adjusted.tsv", sep="\t", index=False)
    full.loc[0, "pvalue"] = 1.4
    full.to_csv(data / "invalid-probability.csv", index=False)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--rscript", default="Rscript")
    p.add_argument("--producers", nargs="+", default=["edgeR", "Seurat", "DESeq2", "muscat"], choices=["edgeR", "Seurat", "DESeq2", "muscat"])
    args = p.parse_args()
    build(args.data.resolve(), args.rscript, args.producers)
