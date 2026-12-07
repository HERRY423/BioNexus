"""Dirty native exports, biological identifiers, reader evidence and paper-ready repairs."""
import gzip
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from bionexus import cli
from bionexus.de.adapters import export_format, result_columns
from bionexus.de.parsers import _load_dataframe
from bionexus.de.repair import adjust
from bionexus.de_audit import audit_differential_expression

FIX = Path(__file__).resolve().parents[2] / "evals/audit_de/fixtures"


@pytest.mark.parametrize(("name", "producer", "gene", "raw", "adjusted"), [
    ("seurat-markers.csv", "Seurat FindMarkers", "Unnamed: 0", "p_val", "p_val_adj"),
    ("kang-cell-scanpy.tsv", "Scanpy rank_genes_groups", "names", "pvals", "pvals_adj"),
    ("parse-paired-de.csv", "DESeq2 / PyDESeq2", "gene", "pvalue", "padj"),
    ("deseq2.csv", "DESeq2 / PyDESeq2", "Unnamed: 0", "pvalue", "padj"),
    ("edger.csv", "edgeR", "Unnamed: 0", "PValue", "FDR"),
    ("muscat.csv", "muscat", "gene", "p_val", "p_adj.glb"),
])
def test_native_files_have_unambiguous_statistical_roles(name, producer, gene, raw, adjusted):
    frame = _load_dataframe(FIX / name)
    assert export_format(frame) == producer
    roles = result_columns(frame)
    assert (roles["gene"], roles["pvalue"], roles["padj"]) == (gene, raw, adjusted)
    assert roles["effect"] in frame


def test_dirty_compressed_mislabeled_file_keeps_ids_and_never_uses_adjustments_as_raw(tmp_path):
    results = tmp_path / "markers.tsv.gz"
    results.write_bytes(gzip.compress('\ufeff\n# export\n"";"p_val_adj";"avg_log2FC"\n"001";0.001;0.8\n'.encode()))
    meta = tmp_path / "meta.tab"
    meta.write_text("patient_id,stim,cell_id\n001,A,x\n01,A,y\n1,B,z\n")
    audit = audit_differential_expression(de_table=results, sample_metadata=meta)
    assert _load_dataframe(results).iloc[0, 0] == "001"
    assert audit.cohort_summary["donors"] == ["001", "01", "1"]
    assert any(c.check_id == "raw_p_column" and c.required_for_pass for c in audit.checks)
    assert not audit.passed


def test_ambiguity_requires_confirmation_and_prompts_keep_stdout_json(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("donor\n\n-\n-\n"))
    assert cli.main(["audit-de", "--sample-sheet", str(FIX / "ambiguous.csv"), "--confirm-columns", "--json"]) == 1
    captured = capsys.readouterr()
    audit = json.loads(captured.out)
    assert "patient_id" in captured.err
    assert audit["metadata_columns_used"] == {"donor": "donor", "condition": "condition"}
    assert audit["cohort_summary"]["n_donors"] == 8
    ambiguous = audit_differential_expression(sample_metadata=FIX / "ambiguous.csv")
    note = next(c for c in ambiguous.checks if c.check_id == "column_donor")
    assert "--donor-col" in note.summary and "patient_id" in note.summary
    assert not ambiguous.passed
    with pytest.raises(ValueError, match="Available columns"):
        audit_differential_expression(sample_metadata=FIX / "ambiguous.csv", donor_col="bad")


def test_limited_donors_and_complete_family_repair():
    audit = audit_differential_expression(sample_metadata=FIX / "small-2.csv")
    tip = next(f.guidance for f in audit.findings if f.rule_id == "BFA-001b")
    assert "ctrl (n=2)" in tip["methods"] and "2 independent donors" in tip["limitations"]
    assert "exploratory" in tip["limitations"]
    assert "bionexus.de.repair design" in tip["command"]
    # In-memory numeric labels are also common in AnnData obs.
    numeric = pd.DataFrame({"donor": np.arange(6), "condition": ["a"] * 3 + ["b"] * 3})
    json.dumps(audit_differential_expression(sample_metadata=numeric).to_dict(), allow_nan=False)
    original = pd.DataFrame({"names": ["01", "02", "03"], "pvals": [0.8, 0.01, 0.02]})
    repaired = adjust(original, True)
    np.testing.assert_allclose(repaired.padj, [.8, .03, .03])
    assert "padj" not in original
    with pytest.raises(ValueError, match="already exist"):
        adjust(repaired, True)
    with pytest.raises(ValueError, match="complete"):
        adjust(original, False)
    assert list(adjust(repaired, True, True).columns[-2:]) == ["padj", "bh_full_family"]
    with pytest.raises(ValueError, match="repeated"):
        adjust(pd.concat([original, original]), True)


def test_missing_donor_labels_do_not_disappear_into_passing_design():
    frame = pd.DataFrame({"donor": ["d1", "d2", "d3", "  "], "condition": ["A", "A", "B", "B"]})
    audit = audit_differential_expression(sample_metadata=frame)
    assert not audit.passed
    note = next(c for c in audit.checks if c.check_id == "incomplete_metadata")
    assert note.required_for_pass and "'donor': 1" in note.summary


def test_ranking_alone_does_not_prove_the_statistical_unit():
    native = audit_differential_expression(de_table=FIX / "kang-cell-scanpy.tsv", sample_metadata=FIX / "kang-null-design.csv")
    assert not native.passed
    assert not any(f.rule_id == "BFA-001" for f in native.findings)
    assert any(c.check_id == "analysis_execution_binding" and c.status.value == "MISSING_EVIDENCE" for c in native.checks)


def test_low_replication_manuscript_and_native_filter_repair_reach_review_bundle(tmp_path, capsys):
    review = tmp_path / "low-n"
    assert cli.main(["audit-de", "--sample-sheet", str(FIX / "small-2.csv"), "--bundle", str(review)]) == 1
    paper = (review / "REVIEW.md").read_text(encoding="utf-8")
    assert "PI-DEC-01" in paper and "Limitations" in paper and "2 independent donors" in paper
    assert "bionexus.de.repair design" in (review / "audit-full.md").read_text(encoding="utf-8")
    rules = audit_differential_expression(de_table=FIX / "edger-inverse.csv", sample_metadata=FIX / "kang-paired-design.csv",
                                          code_path=FIX / "edger-inverse.R")
    fix = next(hit.guidance for hit in rules.findings if hit.rule_id == "BFA-FILTER")
    assert fix["language"] == "r" and "y[keep," in fix["command"]
    assert "prespecified" in fix["limitations"]


def test_replicate_id_requires_confirmation_of_the_biological_unit():
    metadata = pd.DataFrame({"replicate_id": [f"lane{i}" for i in range(6)], "condition": ["A"] * 3 + ["B"] * 3})
    result = audit_differential_expression(sample_metadata=metadata)
    missing = next(c for c in result.checks if c.check_id == "column_donor")
    assert missing.status.value == "MISSING_EVIDENCE" and missing.required_for_pass
    assert "--donor-col" in missing.summary and "replicate_id" in missing.summary
    assert "n_donors" not in result.cohort_summary
    explicit = audit_differential_expression(sample_metadata=metadata, donor_col="replicate_id")
    assert explicit.cohort_summary["n_donors"] == 6
    metadata["donor_id"] = ["D1"] * 3 + ["D2"] * 3
    two = audit_differential_expression(sample_metadata=metadata)
    assert two.cohort_summary["n_donors"] == 2
