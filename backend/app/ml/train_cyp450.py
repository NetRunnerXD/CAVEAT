"""Trains one calibrated LightGBM classifier per CYP450 isoenzyme.

Scaffold split (Bemis-Murcko) keeps chemical series out of both train and test,
so the reported ROC-AUC is not inflated by near-duplicate structures.

Run with:  python -m app.ml.train_cyp450
"""

from __future__ import annotations

import argparse
import json
import logging
import pickle
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.config import settings
from app.ml import featurize

log = logging.getLogger(__name__)

ENZYMES = ["CYP3A4", "CYP2D6", "CYP2C9", "CYP2C19", "CYP1A2"]
MODEL_VERSION_FMT = "lgbm_{enzyme}_v1"
#: Real corpus (PubChem BioAssay AID 1851) when it has been prepared, otherwise
#: the labelled synthetic stand-in.
REAL_CORPUS = settings.processed_dir / "cyp450_bioassay_pubchem_aid1851.csv"
SYNTHETIC_CORPUS = (
    settings.raw_dir / "synthetic_cyp450_bioassay" / "cyp450_bioassay_SYNTHETIC.csv"
)
DEFAULT_CORPUS = REAL_CORPUS if REAL_CORPUS.exists() else SYNTHETIC_CORPUS


def scaffold_split(
    smiles: list[str], test_frac: float = 0.2, seed: int = 20251213
) -> tuple[np.ndarray, np.ndarray]:
    """Bemis-Murcko scaffold split: whole scaffold groups go to one side only.

    Largest groups are placed first (deterministic), which is the standard
    "scaffold split" used in cheminformatics benchmarking.
    """
    groups: dict[str, list[int]] = defaultdict(list)
    for i, smi in enumerate(smiles):
        groups[featurize.bemis_murcko_scaffold(smi)].append(i)

    ordered = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    n_test_target = int(round(len(smiles) * test_frac))
    test_idx: list[int] = []
    train_idx: list[int] = []
    for _, members in ordered:
        if len(test_idx) < n_test_target:
            test_idx.extend(members)
        else:
            train_idx.extend(members)
    # The first (largest) groups would otherwise all land in test; alternate instead.
    if not train_idx:
        train_idx, test_idx = test_idx, []
    return np.asarray(sorted(train_idx)), np.asarray(sorted(test_idx))


def _balanced_scaffold_split(
    smiles: list[str], test_frac: float = 0.2, seed: int = 20251213
) -> tuple[np.ndarray, np.ndarray]:
    """Scaffold split that fills test with small scaffold groups first.

    Assigning the largest scaffold groups to test would put most of the corpus
    there; filling from the smallest groups upward gives a test set of rare
    scaffolds, which is the harder and more honest generalization check.
    """
    groups: dict[str, list[int]] = defaultdict(list)
    for i, smi in enumerate(smiles):
        groups[featurize.bemis_murcko_scaffold(smi)].append(i)
    ordered = sorted(groups.items(), key=lambda kv: (len(kv[1]), kv[0]))
    n_test_target = int(round(len(smiles) * test_frac))
    test_idx: list[int] = []
    train_idx: list[int] = []
    for _, members in ordered:
        if len(test_idx) + len(members) <= n_test_target:
            test_idx.extend(members)
        else:
            train_idx.extend(members)
    return np.asarray(sorted(train_idx)), np.asarray(sorted(test_idx))


def train(corpus_csv: Path = DEFAULT_CORPUS, test_frac: float = 0.2) -> dict[str, Any]:
    from lightgbm import LGBMClassifier
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.metrics import brier_score_loss, roc_auc_score

    settings.models_dir.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(corpus_csv)
    log.info("corpus: %s rows from %s", len(df), corpus_csv)

    smiles = df["canonical_smiles"].astype(str).tolist()
    X, kept, report = featurize.featurize_smiles_list(smiles)
    log.info("standardization: %s", report.as_dict())
    df = df.iloc[kept].reset_index(drop=True)
    kept_smiles = df["canonical_smiles"].astype(str).tolist()

    train_idx, test_idx = _balanced_scaffold_split(kept_smiles, test_frac=test_frac)
    n_scaffolds = len({featurize.bemis_murcko_scaffold(s) for s in kept_smiles})
    train_scaffolds = {featurize.bemis_murcko_scaffold(kept_smiles[i]) for i in train_idx}
    test_scaffolds = {featurize.bemis_murcko_scaffold(kept_smiles[i]) for i in test_idx}
    leakage = train_scaffolds & test_scaffolds
    log.info(
        "scaffold split: %d train / %d test, %d distinct scaffolds, %d shared",
        len(train_idx),
        len(test_idx),
        n_scaffolds,
        len(leakage),
    )

    is_synthetic = "SYNTHETIC" in corpus_csv.name.upper()
    corpus_note = (
        "PubChem BioAssay AID 1851 (NCATS qHTS cytochrome panel): Active=1, Inactive=0, "
        "Inconclusive masked per enzyme"
        if not is_synthetic
        else "labelled synthetic stand-in corpus"
    )
    metrics: dict[str, Any] = {
        "corpus": str(corpus_csv),
        "corpus_is_synthetic": is_synthetic,
        "corpus_note": corpus_note,
        "_RESULT_CAVEAT": (
            "ROC-AUC below is measured on a SYNTHETIC corpus whose labels come from a "
            "descriptor-based generator. It validates the featurization/split/training "
            "pipeline ONLY and is NOT a measure of CYP450 inhibition prediction accuracy."
            if is_synthetic
            else "Measured on the real downloaded bioassay corpus."
        ),
        "featurization": {
            "fingerprint": f"Morgan radius={featurize.FP_RADIUS}, {featurize.FP_BITS} bits",
            "descriptors": featurize.DESCRIPTOR_NAMES,
            "n_features": featurize.N_FEATURES,
        },
        "standardization": report.as_dict(),
        "split": {
            "method": "Bemis-Murcko scaffold split (rare scaffolds held out)",
            "n_train": int(len(train_idx)),
            "n_test": int(len(test_idx)),
            "n_distinct_scaffolds": int(n_scaffolds),
            "scaffolds_shared_between_train_and_test": int(len(leakage)),
        },
        "enzymes": {},
    }

    X_train_all, X_test_all = X[train_idx], X[test_idx]
    for enz in ENZYMES:
        if enz not in df.columns:
            log.warning("%s absent from corpus - skipped", enz)
            continue
        y_raw = df[enz].to_numpy(dtype=float)
        # Mask rows with no usable label for THIS enzyme (Inconclusive /
        # conflicting replicates), keeping the compound for the other enzymes.
        tr_mask = ~np.isnan(y_raw[train_idx])
        te_mask = ~np.isnan(y_raw[test_idx])
        X_train = X_train_all[tr_mask]
        X_test = X_test_all[te_mask]
        y_train = y_raw[train_idx][tr_mask].astype(int)
        y_test = y_raw[test_idx][te_mask].astype(int)

        base = LGBMClassifier(
            n_estimators=400,
            learning_rate=0.05,
            num_leaves=63,
            min_child_samples=20,
            subsample=0.9,
            subsample_freq=1,
            colsample_bytree=0.6,
            reg_lambda=1.0,
            random_state=20251213,
            n_jobs=-1,
            verbose=-1,
        )
        clf = CalibratedClassifierCV(base, method="isotonic", cv=3)
        clf.fit(X_train, y_train)

        proba = clf.predict_proba(X_test)[:, 1]
        auc = float(roc_auc_score(y_test, proba)) if len(set(y_test.tolist())) > 1 else float("nan")
        brier = float(brier_score_loss(y_test, proba))

        version = MODEL_VERSION_FMT.format(enzyme=enz.lower())
        with (settings.models_dir / f"{version}.pkl").open("wb") as fh:
            pickle.dump(clf, fh, protocol=pickle.HIGHEST_PROTOCOL)

        metrics["enzymes"][enz] = {
            "model_version": version,
            "roc_auc_scaffold_split": round(auc, 4),
            "brier_score": round(brier, 4),
            "n_train_labelled": int(len(y_train)),
            "n_test_labelled": int(len(y_test)),
            "positives_train": int(y_train.sum()),
            "positives_test": int(y_test.sum()),
            "prevalence_test": round(float(y_test.mean()), 4),
            "meets_spec_gate_auc_0_80": bool(auc >= 0.80),
        }
        log.info("%s: ROC-AUC=%.4f brier=%.4f", enz, auc, brier)

    (settings.models_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    return metrics


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    args = ap.parse_args()
    m = train(corpus_csv=args.corpus)
    print(json.dumps({"enzymes": m["enzymes"], "split": m["split"]}, indent=2))
