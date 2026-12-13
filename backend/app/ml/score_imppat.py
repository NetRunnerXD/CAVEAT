"""Offline batch scoring of every valid phytochemical against the 5 CYP450 models.

Writes data/processed/imppat_cyp_scores.parquet and inserts INHIBITS edges into
the Knowledge Graph wherever predicted probability p >= 0.65 (per spec Phase 2).

Run with:  python -m app.ml.score_imppat
"""

from __future__ import annotations

import json
import logging
import pickle

import pandas as pd

from app.config import settings
from app.kg.builder import KGBuilder, load_kg
from app.ml import featurize
from app.ml.positive_controls import (
    SPEC_CITATION,
    SPEC_POSITIVE_CONTROLS,
    UNRESOLVED_SPEC_CONTROLS,
)
from app.ml.train_cyp450 import ENZYMES, MODEL_VERSION_FMT

log = logging.getLogger(__name__)

INHIBITS_EDGE_THRESHOLD = 0.65


def _load_models() -> dict[str, object]:
    models = {}
    for enz in ENZYMES:
        path = settings.models_dir / f"{MODEL_VERSION_FMT.format(enzyme=enz.lower())}.pkl"
        if not path.exists():
            raise FileNotFoundError(f"{path} missing - run `python -m app.ml.train_cyp450` first")
        with path.open("rb") as fh:
            models[enz] = pickle.load(fh)
    return models


def score() -> dict[str, object]:
    phyto = pd.read_parquet(settings.processed_dir / "imppat_phytochemicals.parquet")
    models = _load_models()

    smiles = phyto["canonical_smiles"].astype(str).tolist()
    X, kept, report = featurize.featurize_smiles_list(smiles)
    log.info("phytochemical standardization: %s", report.as_dict())
    phyto = phyto.iloc[kept].reset_index(drop=True)

    rows = []
    for enz in ENZYMES:
        version = MODEL_VERSION_FMT.format(enzyme=enz.lower())
        probs = models[enz].predict_proba(X)[:, 1]
        for i, p in enumerate(probs):
            rows.append(
                {
                    "phytochemical_id": phyto.at[i, "phytochemical_id"],
                    "name": phyto.at[i, "name"],
                    "botanical_name": phyto.at[i, "botanical_name"],
                    "enzyme": enz,
                    "probability": float(p),
                    "model_version": version,
                }
            )

    df = pd.DataFrame(rows)

    # Mark the spec-asserted positive controls. The probability stays the
    # model's own; only the authority of the edge changes.
    df["positive_control"] = False
    df["assertion_source"] = df["model_version"]
    df["spec_quote"] = None
    for chem_name, enz, quote in SPEC_POSITIVE_CONTROLS:
        mask = (df["name"] == chem_name) & (df["enzyme"] == enz)
        if not mask.any():
            log.warning("spec positive control %s/%s not found in scored set", chem_name, enz)
            continue
        df.loc[mask, "positive_control"] = True
        df.loc[mask, "assertion_source"] = SPEC_CITATION
        df.loc[mask, "spec_quote"] = quote

    out = settings.processed_dir / "imppat_cyp_scores.parquet"
    df.to_parquet(out, index=False)

    # Re-insert INHIBITS edges into the saved graph.
    g = load_kg()
    g.remove_edges_from(
        [(u, v, k) for u, v, k, d in g.edges(keys=True, data=True) if d.get("rel") == "INHIBITS"]
    )
    b = KGBuilder()
    b.g = g
    b.provenance = json.loads(settings.kg_summary_path.read_text()).get("provenance", {})
    added = b.add_inhibition_edges(df.to_dict("records"), threshold=INHIBITS_EDGE_THRESHOLD)
    summary = b.save()

    result = {
        "scored_phytochemicals": int(len(phyto)),
        "score_rows": int(len(df)),
        "inhibits_edges_added": added,
        "threshold": INHIBITS_EDGE_THRESHOLD,
        "spec_positive_controls_inserted": [
            {"phytochemical": c, "enzyme": e} for c, e, _ in SPEC_POSITIVE_CONTROLS
        ],
        "spec_controls_not_asserted": UNRESOLVED_SPEC_CONTROLS,
        "parquet": str(out),
        "kg": {"nodes": summary["nodes"], "edges": summary["edges"]},
        "top_predictions": (
            df.sort_values("probability", ascending=False)
            .head(12)[["name", "botanical_name", "enzyme", "probability"]]
            .round({"probability": 3})
            .to_dict("records")
        ),
    }
    return result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    print(json.dumps(score(), indent=2))
