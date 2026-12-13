"""Phase 1 acceptance: deterministic ingestion + Knowledge Graph coverage."""

from __future__ import annotations

import json

import pytest

from app.config import settings
from app.kg.builder import load_kg

pytestmark = pytest.mark.skipif(
    not settings.kg_path.exists(), reason="run `python -m app.kg.ingest_all` first"
)

#: High-burden Indian oncology drugs across oral, GI, breast, ovarian,
#: gallbladder and leukemia care, per the Phase 1 acceptance criterion.
HIGH_BURDEN_DRUGS = [
    "cisplatin", "carboplatin", "oxaliplatin", "docetaxel", "paclitaxel",
    "gemcitabine", "fluorouracil", "capecitabine", "irinotecan", "cyclophosphamide",
    "doxorubicin", "epirubicin", "etoposide", "methotrexate", "pemetrexed",
    "vinorelbine", "vincristine", "cytarabine", "daunorubicin", "imatinib",
    "dasatinib", "nilotinib", "tamoxifen", "letrozole", "trastuzumab",
    "rituximab", "bevacizumab", "gefitinib", "osimertinib", "olaparib",
    "azacitidine", "mercaptopurine", "ifosfamide", "bortezomib",
]


def test_kg_artifacts_exist():
    assert settings.kg_path.exists()
    assert settings.kg_summary_path.exists()
    summary = json.loads(settings.kg_summary_path.read_text())
    assert summary["nodes"] > 0 and summary["edges"] > 0
    for kind in ("CancerCondition", "Regimen", "ChemoDrug", "MetabolicEnzyme", "IndianHerb", "Phytochemical"):
        assert summary["node_kinds"].get(kind, 0) > 0, f"no {kind} nodes"


def test_ingestion_is_deterministic():
    """Re-running the builder yields the same node/edge counts."""
    from app.kg.ingest_all import ingest

    before = json.loads(settings.kg_summary_path.read_text())
    after = ingest()
    assert (before["nodes"], before["edges"]) == (after["nodes"], after["edges"])


def test_at_least_30_high_burden_drugs_resolve():
    """Each drug must reach a HemOnc regimen AND carry OpenFDA label metadata."""
    g = load_kg()
    resolved = []
    for drug in HIGH_BURDEN_DRUGS:
        nid = f"drug:{drug}"
        if nid not in g:
            continue
        in_regimen = any(
            g.nodes[pred].get("kind") == "Regimen" for pred in g.predecessors(nid)
        )
        has_label = bool(g.nodes[nid].get("openfda_set_id"))
        # metadata = a boxed warning, a CYP450 edge, or an explicit empty warning field
        has_meta = has_label and (
            "boxed_warning" in g.nodes[nid]
            or any(d.get("rel") == "METABOLIZED_BY" for _, _, d in g.out_edges(nid, data=True))
        )
        if in_regimen and has_meta:
            resolved.append(drug)
    assert len(resolved) >= 30, f"only {len(resolved)} resolved: {resolved}"


def test_every_metabolized_by_edge_is_sourced():
    g = load_kg()
    for u, v, data in g.edges(data=True):
        if data.get("rel") == "METABOLIZED_BY":
            assert data.get("source"), f"{u}->{v} METABOLIZED_BY has no source"
            assert data.get("mechanism") in {"clearance_substrate", "prodrug_activation"}


def test_mechanism_sources_are_what_they_claim():
    """Docetaxel/CYP3A4 comes from a real label; tamoxifen/CYP2D6 from the spec."""
    g = load_kg()
    docetaxel = {
        v: d
        for _, v, d in g.out_edges("drug:docetaxel", data=True)
        if d.get("rel") == "METABOLIZED_BY"
    }
    edge = docetaxel["enz:CYP3A4"]
    assert edge["mechanism"] == "clearance_substrate"
    assert edge["source"].startswith("openfda:"), edge["source"]
    assert "metaboli" in edge["evidence_text"].lower(), edge["evidence_text"]

    tamoxifen = [
        d
        for _, v, d in g.out_edges("drug:tamoxifen", data=True)
        if v == "enz:CYP2D6" and d.get("rel") == "METABOLIZED_BY"
    ]
    prodrug = [d for d in tamoxifen if d["mechanism"] == "prodrug_activation"]
    assert prodrug, "tamoxifen/CYP2D6 prodrug activation edge missing"
    assert prodrug[0]["assertion_source"].startswith("spec:"), (
        "the prodrug mechanism is asserted by the specification, not by a label, "
        "and must say so"
    )


def test_unspecified_cyp_mentions_never_become_edges():
    """A CYP450 named on a label with no stated mechanism must not be a typed edge."""
    g = load_kg()
    for _, _, d in g.edges(data=True):
        if d.get("rel") == "METABOLIZED_BY":
            assert d["mechanism"] != "unspecified"


def test_provenance_claims_are_backed_by_artifacts():
    """Anything marked real_download must have the real artefact on disk."""
    summary = json.loads(settings.kg_summary_path.read_text())
    backing = {
        "openfda": settings.raw_dir / "openfda" / "openfda_labels_faers.json",
        "cyp450_bioassay": settings.processed_dir / "cyp450_corpus_stats.json",
        "hemonc_drug_and_condition_identity": (
            settings.raw_dir / "hemonc_ccby" / "2026-11-23.ccby_concepts.csv"
        ),
    }
    for source, prov in summary["provenance"].items():
        if prov != "real_download":
            assert prov == "SYNTHETIC_FIXTURE", f"{source}: unexpected provenance {prov}"
            continue
        path = backing.get(source)
        assert path is not None and path.exists(), f"{source} claims real_download, no artefact"
        if path.suffix == ".json":
            payload = json.loads(path.read_text())
            assert payload.get("_PROVENANCE", payload.get("provenance")) == "real_download"
        else:
            # A downloaded table carries no provenance banner of its own, so the
            # check is that the file is really there and really has rows.
            with path.open() as fh:
                header = fh.readline()
                first = fh.readline()
            assert header.strip() and first.strip(), f"{path.name} is empty"


def test_blocked_sources_carry_a_reason():
    summary = json.loads((settings.processed_dir / "ingest_summary.json").read_text())
    for source, prov in summary["provenance"].items():
        if prov == "SYNTHETIC_FIXTURE":
            assert summary["blocked_sources"].get(source), f"{source} has no recorded reason"


def test_duckdb_tables_queryable():
    import duckdb

    con = duckdb.connect(str(settings.duckdb_path), read_only=True)
    names = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    assert {"hemonc_regimens", "faers_pairs", "openfda_drug_enzymes", "imppat_phytochemicals"} <= names
    assert con.execute("SELECT count(*) FROM hemonc_regimens").fetchone()[0] >= 40
    con.close()
