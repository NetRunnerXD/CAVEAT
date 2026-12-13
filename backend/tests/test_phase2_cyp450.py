"""Phase 2 acceptance: CYP450 model gates and positive-control sabotage paths."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from app.config import settings
from app.kg.builder import load_kg
from app.ml.train_cyp450 import ENZYMES

METRICS = settings.models_dir / "metrics.json"
SCORES = settings.processed_dir / "imppat_cyp_scores.parquet"

pytestmark = pytest.mark.skipif(
    not METRICS.exists(), reason="run `python -m app.ml.train_cyp450` first"
)


@pytest.fixture(scope="module")
def metrics() -> dict:
    return json.loads(METRICS.read_text())


def test_all_five_models_trained(metrics):
    assert set(metrics["enzymes"]) == set(ENZYMES)
    for enz in ENZYMES:
        path = settings.models_dir / f"{metrics['enzymes'][enz]['model_version']}.pkl"
        assert path.exists(), f"{enz} model file missing"


def test_scaffold_split_has_no_leakage(metrics):
    assert metrics["split"]["scaffolds_shared_between_train_and_test"] == 0
    assert metrics["split"]["n_test"] > 0


def test_featurization_matches_spec(metrics):
    f = metrics["featurization"]
    assert f["fingerprint"] == "Morgan radius=2, 2048 bits"
    assert len(f["descriptors"]) == 8
    assert f["n_features"] == 2056


def test_roc_auc_gate(metrics):
    """ROC-AUC >= 0.80 per isoenzyme.

    Only meaningful on the real corpus; on a synthetic stand-in the assertion is
    skipped rather than reported as a pass.
    """
    if metrics["corpus_is_synthetic"]:
        pytest.skip("corpus is a synthetic stand-in - the 0.80 gate is not a real result")
    failures = {
        enz: m["roc_auc_scaffold_split"]
        for enz, m in metrics["enzymes"].items()
        if not m["meets_spec_gate_auc_0_80"]
    }
    assert not failures, f"below the 0.80 gate: {failures}"


def test_calibration_metrics_saved(metrics):
    for enz, m in metrics["enzymes"].items():
        assert 0.0 <= m["brier_score"] <= 1.0, enz


def test_offline_batch_scoring_written():
    assert SCORES.exists()
    df = pd.read_parquet(SCORES)
    assert set(df["enzyme"]) == set(ENZYMES)
    assert df["probability"].between(0, 1).all()


def test_inhibits_edges_respect_threshold():
    g = load_kg()
    edges = [d for _, _, d in g.edges(data=True) if d.get("rel") == "INHIBITS"]
    assert edges, "no INHIBITS edges in the graph"
    for d in edges:
        assert d["prob"] >= 0.65 or d["positive_control"], d


def test_piperine_cyp3a4_positive_control():
    """Spec Phase 2 positive control: Piper nigrum / piperine against CYP3A4."""
    g = load_kg()
    piperine = [
        n for n, d in g.nodes(data=True)
        if d.get("kind") == "Phytochemical" and d.get("name") == "Piperine"
    ]
    assert piperine, "piperine not in the graph"
    edges = [
        d for _, v, d in g.out_edges(piperine[0], data=True)
        if v == "enz:CYP3A4" and d.get("rel") == "INHIBITS"
    ]
    assert edges, "no piperine -> CYP3A4 INHIBITS edge"
    assert edges[0]["prob"] >= 0.75, f"below the CRITICAL bar: {edges[0]['prob']}"


def test_positive_control_provenance_chain():
    """The full 4-node chain herb -> phytochemical -> enzyme <- drug must resolve."""
    g = load_kg()
    herb = "herb:piper_nigrum"
    assert herb in g
    chems = [v for _, v, d in g.out_edges(herb, data=True) if d.get("rel") == "CONTAINS_COMPOUND"]
    assert chems
    enzymes = {
        v
        for c in chems
        for _, v, d in g.out_edges(c, data=True)
        if d.get("rel") == "INHIBITS"
    }
    assert "enz:CYP3A4" in enzymes
    drugs = [
        u
        for u, v, d in g.in_edges("enz:CYP3A4", data=True)
        if d.get("rel") == "METABOLIZED_BY" and d.get("mechanism") == "clearance_substrate"
    ]
    assert "drug:docetaxel" in drugs, "docetaxel/CYP3A4 clearance edge missing"
