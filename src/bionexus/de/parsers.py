"""
Parsers, loaders, and column heuristics for differential expression inputs.
"""

from __future__ import annotations

import csv
import gzip
import io
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, Iterable, Optional, Sequence, Union

from bionexus.de_audit_extract import extract_rank_genes_groups

if TYPE_CHECKING:
    import pandas as pd
else:
    try:
        import pandas as pd
    except ImportError:
        pd = None

logger = logging.getLogger(__name__)

DONOR_KEYWORDS = [
    "donor",
    "donor_id",
    "patient",
    "patient_id",
    "subject",
    "mouse_id",
    "subject_id",
    "individual",
    "participant_id",
    "specimen",
    "sample",
    "sample_id",
]
CONDITION_KEYWORDS = [
    "condition",
    "group",
    "disease",
    "status",
    "treatment",
    "stim",
    "genotype",
    "phenotype",
    "cohort",
]
CELLTYPE_KEYWORDS = [
    "cell_type",
    "celltype",
    "cluster",
    "leiden",
    "louvain",
    "seurat_clusters",
    "annotation",
    "cell_label",
    "lineage",
]
BATCH_KEYWORDS = [
    "batch",
    "pool",
    "lane",
    "run",
    "experiment",
    "date",
    "seq_run",
    "gem_group",
    "orig.ident",
]


def _match_column(cols: Iterable[str], keywords: Sequence[str]) -> Optional[str]:
    """Find best matching column name ignoring case and punctuation."""
    lower_map = {c.lower().replace("_", "").replace("-", ""): c for c in cols}
    for kw in keywords:
        clean_kw = kw.lower().replace("_", "").replace("-", "")
        if clean_kw in lower_map:
            return lower_map[clean_kw]
    # Substring search
    for kw in keywords:
        clean_kw = kw.lower().replace("_", "").replace("-", "")
        for k_norm, orig in lower_map.items():
            if clean_kw in k_norm:
                return orig
    return None


def _load_anndata(path: Union[str, Path]) -> Any:
    """Load an AnnData object from an .h5ad path."""
    try:
        import anndata as ad
        return ad.read_h5ad(path)
    except Exception as e:
        raise RuntimeError(f"Failed to load AnnData from {path}: {e}")


def _load_dataframe(obj: Union[pd.DataFrame, str, Path], *, metadata: bool = False) -> pd.DataFrame:
    """Load a pandas DataFrame from memory or file."""
    if pd is not None and isinstance(obj, pd.DataFrame):
        return obj
    path = Path(obj)
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")
    if pd is None:
        raise RuntimeError("pandas is required to load tabular data")
    with path.open("rb") as stream:
        return read_export(stream, metadata=metadata)


def read_export(stream: BinaryIO, *, metadata: bool = False) -> pd.DataFrame:
    """Read the same bytes for ordinary imports and receipt verification."""
    compressed = stream.read(2) == b"\x1f\x8b"
    stream.seek(0)
    binary = gzip.GzipFile(fileobj=stream) if compressed else stream
    with io.TextIOWrapper(binary, encoding="utf-8-sig", newline="") as text:
        header = text.readline()
        skipped = 0
        while header and (not header.strip() or header.lstrip().startswith("#")):
            skipped += 1
            header = text.readline()
        if not header:
            raise ValueError("Empty export. Supply a header and data rows.")
        try:
            sep = csv.Sniffer().sniff(header, delimiters=",\t;").delimiter
        except csv.Error:
            sep = ","
        columns = next(csv.reader([header], delimiter=sep))
        stripped = [name.strip() for name in columns]
        if len(set(stripped)) != len(stripped):
            raise ValueError(f"Duplicate column names in export: {stripped}")
        text.seek(0)
        # Preserve identifiers such as 01 and 001, even for unfamiliar column names.
        from bionexus.de.adapters import RESULT_ALIASES, ROLE_ALIASES, key
        id_roles = (*ROLE_ALIASES["donor"], *ROLE_ALIASES["condition"], *ROLE_ALIASES["batch"],
                    *ROLE_ALIASES["cell_type"], *RESULT_ALIASES["gene"], "cell_id", "barcode", "sample_id")
        id_keys = {key(c) for c in id_roles}
        identifiers = {name or "Unnamed: 0": str for name in columns if not name.strip() or key(name) in id_keys}
        frame = pd.read_csv(text, sep=sep, skiprows=skipped, dtype=str if metadata else identifiers)
        frame.columns = frame.columns.str.strip()
        return frame


def _has_unique_cell_ids(frame: pd.DataFrame) -> bool:
    """Recognize one row per named cell in a standalone metadata table."""
    if "cell_id" in frame.columns:
        ids = frame["cell_id"]
    elif {"nCount_RNA", "nFeature_RNA", "Unnamed: 0"}.issubset(frame.columns):
        ids = frame["Unnamed: 0"]
    elif frame.index.name == "cell_id":
        ids = frame.index.to_series()
    else:
        return False
    ids = ids.astype("string").fillna("").str.strip()
    return bool(not ids.empty and ids.ne("").all() and ids.is_unique)


def _extract_de_from_anndata_uns(adata: Any) -> pd.DataFrame:
    """Extract a DE table from Scanpy uns; empty frame only when error is reported by caller."""
    extracted = extract_rank_genes_groups(adata)
    if extracted.error or extracted.frame is None:
        logger.info("rank_genes_groups extraction failed: %s", extracted.error)
        return pd.DataFrame() if pd is not None else None
    return extracted.frame
