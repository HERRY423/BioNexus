"""Regenerate compact public cases and the balanced donor-label experiment."""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from pathlib import Path

import anndata as ad
import numpy as np
import pandas as pd
import scanpy as sc
from pydeseq2.dds import DeseqDataSet
from pydeseq2.ds import DeseqStats
from scipy import sparse, stats

ROOT = Path(__file__).resolve().parents[2]
KANG = "data/flagship/kang2018_pbmc_ifnb/pbmc_ifnb_counts.h5ad"
PARSE = "data/independent/parse10m_pbmc_ifnb_natural_v1/parse_ifnb_pbs_pseudobulk.h5ad"
SOURCES = {KANG: "46122ba4e196561a781123614d856fed7d1ca05743d39a1d117597fd6d0bb993",
           PARSE: "9da454ffb683df48b4fb4ce00986453969e1821cea942955d83f621d5304d07a"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def select(names, eligible, n=512):
    indices = np.flatnonzero(eligible)
    return sorted(sorted(indices, key=lambda i: hashlib.sha256(str(names[i]).encode()).digest())[:n])


def fit(counts, meta, formula, test, ref, prefix, out):
    dds = DeseqDataSet(counts=counts, metadata=meta, design=formula, n_cpus=1)
    dds.deseq2()
    ds = DeseqStats(dds, contrast=["condition", test, ref], n_cpus=1)
    ds.summary()
    table = out / f"{prefix}-de.csv"
    ds.results_df.rename_axis("gene").to_csv(table)
    design = out / f"{prefix}-design.csv"
    meta.rename_axis("sample_id").to_csv(design)
    record = dict(method="PyDESeq2", statistical_unit="donor", aggregation="donor_pseudobulk",
                  design=formula, design_matrix_columns=list(dds.obsm["design_matrix"].columns),
                  fit_status="COMPLETE", result_sha256=digest(table), sample_metadata_sha256=digest(design),
                  n_donors=int(meta.donor.nunique()), donor_ids=sorted(meta.donor.unique()))
    (out / f"{prefix}-execution.json").write_text(json.dumps(record, indent=2) + "\n")


def small_null(out, ids, index, logcounts, donor_logcpm):
    # Select the first four IDs lexicographically, without reference to expression.
    kept = index < 4
    labels = index[kept]
    profiles = donor_logcpm[:4]
    splits = list(itertools.combinations(range(4), 2))
    take = np.array([[i in pair for i in range(4)] for pair in splits])
    contrasts = (2 * take.astype(float) - 1) @ profiles / 2
    rows = []
    for i in np.flatnonzero(take[:, 0]):
        group = take[i, labels]
        cell_p = stats.mannwhitneyu(logcounts[kept][group], logcounts[kept][~group], axis=0, method="asymptotic").pvalue
        donor_p = (abs(contrasts) >= abs(contrasts[i]) - 1e-12).mean(axis=0)
        rows.append({"group_A_donors": ",".join(ids[:4][take[i]]), "group_B_donors": ",".join(ids[:4][~take[i]]),
                     "cells_A": int(group.sum()), "cells_B": int((~group).sum()),
                     "cell_BH05": int((stats.false_discovery_control(cell_p) < .05).sum()),
                     "donor_exact_BH05": int((stats.false_discovery_control(donor_p) < .05).sum())})
    pd.DataFrame(rows).to_csv(out / "null-two-per-group.csv", index=False)


def kang(out):
    a = ad.read_h5ad(ROOT / KANG)
    a = a[(a.obs.condition == "ctrl") & (a.obs.geo_cell_type == "CD14+ Monocytes")].copy()
    raw = sparse.csr_matrix(a.X)
    totals = np.asarray(raw.sum(axis=1)).ravel()
    assert np.all(totals > 0)
    donors = a.obs.donor.astype(str).to_numpy()
    ids, index = np.unique(donors, return_inverse=True)
    features = select(a.var_names, np.asarray((raw > 0).sum(axis=0)).ravel() >= 20)
    counts = raw[:, features].toarray()
    names = a.var_names[features]
    logcounts = np.log1p(counts.astype(np.float64) * (1e4 / totals[:, None].astype(np.float64)))
    membership = np.eye(len(ids))[index].T
    pseudobulk = membership @ counts
    donor_logcpm = np.log1p(1e6 * pseudobulk / (membership @ totals)[:, None])
    small_null(out, ids, index, logcounts, donor_logcpm)
    # Use every balanced split once for reporting. Include both directions in the exact two-sided null.
    splits = list(itertools.combinations(range(len(ids)), 4))
    assert len(splits) == 70
    take = np.zeros((len(splits), len(ids)), dtype=bool)
    for i, split in enumerate(splits):
        take[i, list(split)] = True
    contrasts = (take.astype(float) * 2 - 1) @ donor_logcpm / 4
    # Pool tie-corrected ranks once. SciPy's test is independently checked for the first split below.
    ranks = stats.rankdata(logcounts, axis=0)
    rank_sums = membership @ ranks
    ties = np.array([stats.tiecorrect(ranks[:, i]) for i in range(ranks.shape[1])])
    n = len(donors)
    rows = []
    for i in np.flatnonzero(take[:, 0]):
        mask = take[i, index]
        n1, n0 = mask.sum(), (~mask).sum()
        delta = (take[i] @ rank_sums) - n1 * (n + 1) / 2
        sd = np.sqrt(n1 * n0 * (n + 1) * ties / 12)
        z = np.divide(np.maximum(0, abs(delta) - .5), sd, out=np.zeros_like(delta), where=sd > 0)
        cell_p = 2 * stats.norm.sf(z)
        donor_p = (abs(contrasts) >= abs(contrasts[i]) - 1e-12).mean(axis=0)
        if not rows:
            ref = stats.mannwhitneyu(logcounts[mask], logcounts[~mask], method="asymptotic", axis=0).pvalue
            np.testing.assert_allclose(cell_p, ref, atol=1e-9)
        rows.append({"group_A_donors": ",".join(ids[take[i]]), "cells_A": int(n1), "cells_B": int(n0),
                     "cell_BH05": int((stats.false_discovery_control(cell_p) < .05).sum()),
                     "donor_exact_BH05": int((stats.false_discovery_control(donor_p) < .05).sum())})
    pd.DataFrame(rows).to_csv(out / "null-splits.csv", index=False)
    cond = np.where(take[0], "A", "B")
    sample = pd.DataFrame({"donor": ids, "condition": cond}, index=["s" + x for x in ids])
    fit(pd.DataFrame(pseudobulk.astype(int), index=sample.index, columns=names), sample, "~ condition", "A", "B", "kang-null", out)
    obs = pd.DataFrame({"donor": donors, "condition": cond[index], "cell_type": "CD14+ Monocytes"}, index=a.obs_names)
    h = ad.AnnData(sparse.csr_matrix(logcounts.astype("float32")), obs=obs, var=pd.DataFrame(index=names))
    h.layers["counts"] = sparse.csr_matrix(counts.astype("int32"))
    h.uns["log1p"] = {"base": None}
    sc.tl.rank_genes_groups(h, groupby="condition", method="wilcoxon", groups=["A"], reference="B", tie_correct=True)
    h.write_h5ad(out / "kang-cell-wilcoxon.h5ad", compression="gzip")
    sc.get.rank_genes_groups_df(h, group="A").to_csv(out / "kang-cell-scanpy.tsv", sep="\t", index=False)
    print("Kang null experiment:", len(ids), "donors", n, "cells", len(features), "genes", len(rows), "splits")


def parse(out):
    a = ad.read_h5ad(ROOT / PARSE)
    x = a.X.toarray() if sparse.issparse(a.X) else np.asarray(a.X)
    meta = a.obs[["donor", "cytokine"]].astype(str).rename(columns={"cytokine": "condition"})
    features = select(a.var_names, (x >= 10).sum(axis=0) >= 12)
    counts = pd.DataFrame(x[:, features].astype(int), columns=a.var_names[features], index=meta.index)
    fit(counts, meta, "~ donor + condition", "IFN-beta", "PBS", "parse-paired", out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    for path, sha in SOURCES.items():
        if digest(ROOT / path) != sha:
            raise SystemExit(f"Input checksum mismatch: {path}")
    args.out.mkdir(parents=True, exist_ok=False)
    kang(args.out)
    parse(args.out)
