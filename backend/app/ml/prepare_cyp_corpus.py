"""Turns the downloaded PubChem AID 1851 activity table into a training corpus.

AID 1851 ("Cytochrome panel assay with activity outcomes", NCATS qHTS, Veith et
al.) reports one row per substance per isozyme panel. This module pivots it to
one row per compound with five binary labels:

    Active -> 1, Inactive -> 0, Inconclusive -> missing (masked per enzyme, so an
    inconclusive CYP2D6 reading does not throw away that compound's CYP3A4 label)

Run with:  python -m app.ml.prepare_cyp_corpus
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd

from app.config import settings

log = logging.getLogger(__name__)

PANEL_TO_ENZYME = {
    "p450-cyp3a4": "CYP3A4",
    "p450-cyp2d6": "CYP2D6",
    "p450-cyp2c9": "CYP2C9",
    "p450-cyp2c19": "CYP2C19",
    "p450-cyp1a2": "CYP1A2",
}
ENZYMES = list(PANEL_TO_ENZYME.values())

DEFAULT_RAW = settings.raw_dir / "pubchem_aid1851" / "aid1851_activity.csv"
OUT_CSV = settings.processed_dir / "cyp450_bioassay_pubchem_aid1851.csv"


def prepare(raw_csv: Path = DEFAULT_RAW) -> dict:
    from app.ml import featurize

    df = pd.read_csv(raw_csv, low_memory=False)
    df = df[df["Panel Name"].astype(str).isin(PANEL_TO_ENZYME)].copy()
    df["enzyme"] = df["Panel Name"].map(PANEL_TO_ENZYME)
    df["label"] = df["PUBCHEM_ACTIVITY_OUTCOME"].map({"Active": 1, "Inactive": 0})

    smiles = (
        df.dropna(subset=["PUBCHEM_EXT_DATASOURCE_SMILES"])
        .groupby("PUBCHEM_SID")["PUBCHEM_EXT_DATASOURCE_SMILES"]
        .first()
    )
    labels = df.pivot_table(
        index="PUBCHEM_SID", columns="enzyme", values="label", aggfunc="first"
    )
    out = labels.join(smiles.rename("raw_smiles"), how="inner").reset_index()
    out = out.dropna(subset=["raw_smiles"])

    # Standardize once here so the training run and the scorer share one
    # canonical form; salts in the source SMILES are stripped.
    canon = out["raw_smiles"].map(featurize.canonical_smiles)
    n_unparseable = int(canon.isna().sum())
    out = out.assign(canonical_smiles=canon).dropna(subset=["canonical_smiles"])

    # Collapse duplicate structures (same compound submitted as several SIDs).
    agg = {enz: "mean" for enz in ENZYMES if enz in out.columns}
    collapsed = out.groupby("canonical_smiles", as_index=False).agg(
        {"PUBCHEM_SID": "first", **agg}
    )
    for enz in ENZYMES:
        if enz in collapsed.columns:
            # a structure with conflicting replicate calls (mean strictly between
            # 0 and 1) is masked rather than forced to a side
            collapsed[enz] = collapsed[enz].where(collapsed[enz].isin([0.0, 1.0]))

    collapsed = collapsed.rename(columns={"PUBCHEM_SID": "compound_id"})
    collapsed["compound_id"] = collapsed["compound_id"].astype("Int64").astype(str)
    cols = ["compound_id", "canonical_smiles", *[e for e in ENZYMES if e in collapsed.columns]]
    collapsed = collapsed[cols]
    settings.processed_dir.mkdir(parents=True, exist_ok=True)
    collapsed.to_csv(OUT_CSV, index=False)

    stats = {
        "source": str(raw_csv),
        "source_assay": "PubChem BioAssay AID 1851 - Cytochrome panel assay with activity outcomes",
        "provenance": "real_download",
        "activity_rows_in": int(len(df)),
        "compounds_out": int(len(collapsed)),
        "smiles_unparseable_dropped": n_unparseable,
        "per_enzyme": {
            enz: {
                "labelled": int(collapsed[enz].notna().sum()),
                "active": int((collapsed[enz] == 1).sum()),
                "inactive": int((collapsed[enz] == 0).sum()),
                "masked_inconclusive_or_conflicting": int(collapsed[enz].isna().sum()),
            }
            for enz in ENZYMES
            if enz in collapsed.columns
        },
        "csv": str(OUT_CSV),
    }
    (settings.processed_dir / "cyp450_corpus_stats.json").write_text(json.dumps(stats, indent=2))
    return stats


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    print(json.dumps(prepare(), indent=2))
