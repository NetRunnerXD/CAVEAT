"""Deterministic ingestion: real downloads where reachable, labelled fixtures elsewhere.

Current source status (see data/processed/download_attempts.json for the record):

  OpenFDA labels + FAERS  real_download   api.fda.gov, 49 labels + FAERS counts
  PubChem AID 1851        real_download   16,484 compounds, 5-isozyme CYP panel
  HemOnc Ontology         SYNTHETIC_FIXTURE   Dataverse requires a Guestbook response
  IMPPAT 2.0              SYNTHETIC_FIXTURE   site answers a Cloudflare bot challenge

Run with:  python -m app.kg.ingest_all
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

import pandas as pd

from app.config import settings
from app.kg import ingest_hemonc, make_fixtures, sources
from app.kg.builder import KGBuilder
from app.kg.spec_assertions import SPEC_CITATION, SPEC_DRUG_ENZYME_ASSERTIONS

log = logging.getLogger(__name__)

REAL_OPENFDA = settings.raw_dir / "openfda" / "openfda_labels_faers.json"

#: Why a source is on a fixture. Surfaced through /health and the dashboard.
BLOCKED_REASONS = {
    "hemonc_regimens": (
        "The HemOnc CC BY subset the user supplied has no Regimen concept class and no "
        "studies table, so the regimen groupings and their study counts stay a labelled "
        "fixture. Both are in 'HemOncKB additional tables.zip' in the full HemOncKB "
        "dataset (doi:10.7910/DVN/FPO4HB), which Harvard Dataverse gates behind its "
        "Guestbook form (guestbookID 383). That form asks for the user's name, email, "
        "institution and purpose, which is theirs to submit, not this build's."
    ),
    "imppat": (
        "cb.imsc.res.in answers an automated bot challenge (Cloudflare, cf-mitigated: "
        "challenge). Not worked around; the files need downloading by hand."
    ),
}


def _fixture(source: str, fixture_path: Path, builder_fn) -> dict[str, Any]:
    if not fixture_path.exists():
        builder_fn()
    return json.loads(fixture_path.read_text())


def ingest(rebuild_fixtures: bool = False, refetch_openfda: bool = False) -> dict[str, Any]:
    settings.processed_dir.mkdir(parents=True, exist_ok=True)
    if rebuild_fixtures:
        make_fixtures.build_all()

    attempts: list[sources.SourceAttempt] = []

    # ---------------------------------------------------------- OpenFDA (real)
    if refetch_openfda or not REAL_OPENFDA.exists():
        from app.kg.ingest_openfda import ingest as fetch_openfda

        attempts.extend(sources.attempt_download("openfda_label"))
        if any(a.ok for a in attempts):
            fetch_openfda()
    if REAL_OPENFDA.exists():
        openfda = json.loads(REAL_OPENFDA.read_text())
        openfda_prov = sources.REAL
    else:
        openfda = _fixture(
            "openfda",
            settings.raw_dir / "synthetic_openfda" / "openfda_labels_faers.json",
            make_fixtures.build_openfda_fixture,
        )
        openfda_prov = sources.FIXTURE

    # ------------------------------------------- HemOnc (part real, part fixture)
    # The user supplied the CC BY subset by hand. It carries real drug and
    # condition identity, drug classes, FDA indications and approval years, but
    # it has no Regimen concept class and no studies table, so the regimen
    # groupings and their study counts stay a labelled fixture.
    hemonc = _fixture(
        "hemonc",
        settings.raw_dir / "synthetic_hemonc" / "hemonc_regimens.json",
        make_fixtures.build_hemonc_fixture,
    )
    hemonc_prov = sources.FIXTURE
    hemonc_real = ingest_hemonc.available()
    if not hemonc_real:
        attempts.extend(sources.attempt_download("hemonc"))

    # ------------------------------------------------------ IMPPAT (blocked)
    attempts.extend(sources.attempt_download("imppat"))
    imppat = _fixture(
        "imppat",
        settings.raw_dir / "synthetic_imppat" / "imppat_plants.json",
        make_fixtures.build_imppat_fixture,
    )
    imppat_prov = sources.FIXTURE

    # ------------------------------------------------- PubChem bioassay (real)
    corpus_stats_path = settings.processed_dir / "cyp450_corpus_stats.json"
    bioassay_prov = (
        sources.REAL
        if corpus_stats_path.exists()
        and json.loads(corpus_stats_path.read_text()).get("provenance") == sources.REAL
        else sources.FIXTURE
    )

    sources.write_attempt_log(attempts)

    # ------------------------------------------------------------------ graph
    b = KGBuilder()
    b.add_hemonc(hemonc, hemonc_prov)
    b.add_openfda(openfda, openfda_prov)
    b.add_imppat(imppat, imppat_prov)
    hemonc_report: dict[str, Any] | None = None
    if hemonc_real:
        hemonc_tables = ingest_hemonc.load_tables()
        hemonc_report = ingest_hemonc.enrich_graph(b, hemonc_tables)
        hemonc_report["studies"] = ingest_hemonc.studies_available(hemonc_tables)
        ingest_hemonc.write_catalog_tables(hemonc_tables)
    spec_edges = _add_spec_assertions(b)
    b.provenance = {
        "openfda": openfda_prov,
        "hemonc_regimens": hemonc_prov,
        "hemonc_drug_and_condition_identity": (
            sources.REAL if hemonc_real else sources.FIXTURE
        ),
        "imppat": imppat_prov,
        "cyp450_bioassay": bioassay_prov,
    }

    scores_path = settings.processed_dir / "imppat_cyp_scores.parquet"
    inhibits = 0
    if scores_path.exists():
        df = pd.read_parquet(scores_path)
        inhibits = b.add_inhibition_edges(df.to_dict("records"))

    summary = b.save()
    summary["spec_asserted_mechanism_edges"] = spec_edges
    summary["inhibits_edges_from_existing_scores"] = inhibits
    summary["blocked_sources"] = {
        k: v for k, v in BLOCKED_REASONS.items() if b.provenance.get(k) == sources.FIXTURE
    }
    if hemonc_report is not None:
        summary["hemonc_ccby"] = hemonc_report

    _write_tables(hemonc, openfda, imppat)

    # Re-attach the per-drug FAERS comparator, which lives in its own download.
    # Without this, a rebuild would drop the column and Vector 1 would fall back
    # to raw PRR, which flags every reaction a chemotherapy drug causes alone.
    from app.kg import faers_drug_baseline

    baseline = faers_drug_baseline.load_baseline()
    if baseline:
        summary["faers_drug_baseline"] = faers_drug_baseline.apply_to_duckdb(baseline)
    else:
        summary["faers_drug_baseline"] = {
            "status": "not downloaded",
            "detail": (
                "Run python -m app.kg.faers_drug_baseline to fetch each drug's own "
                "reaction rates. Until then Vector 1 reports no FAERS findings, because "
                "raw PRR alone cannot tell an interaction from the drug's own effects."
            ),
        }

    (settings.processed_dir / "ingest_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    return summary


def _add_spec_assertions(b: KGBuilder) -> list[dict[str, Any]]:
    """Mechanisms the specification states that no downloaded label asserts."""
    from app.kg.builder import drug_id, enzyme_id

    added = []
    for drug, enzyme, mechanism, weight, quote in SPEC_DRUG_ENZYME_ASSERTIONS:
        did, eid = drug_id(drug), enzyme_id(enzyme)
        if did not in b.g or eid not in b.g:
            log.warning("spec assertion %s/%s skipped: node missing", drug, enzyme)
            continue
        existing = [
            d
            for _, v, d in b.g.out_edges(did, data=True)
            if v == eid and d.get("rel") == "METABOLIZED_BY" and d.get("mechanism") == mechanism
        ]
        if existing:
            continue
        b.g.add_edge(
            did,
            eid,
            key=f"METABOLIZED_BY::{eid}::{mechanism}",
            rel="METABOLIZED_BY",
            mechanism=mechanism,
            pathway_weight=weight,
            source=SPEC_CITATION,
            assertion_source=SPEC_CITATION,
            spec_quote=quote,
            evidence_text=quote,
        )
        added.append({"drug": drug, "enzyme": enzyme, "mechanism": mechanism})
    return added


def _write_tables(hemonc: dict, openfda: dict, imppat: dict) -> None:
    import duckdb

    p = settings.processed_dir
    regimens = pd.DataFrame(hemonc["regimens"])
    regimens["component_drugs"] = regimens["component_drugs"].apply(lambda xs: "|".join(xs))
    conditions = pd.DataFrame(hemonc["conditions"])
    faers = pd.DataFrame(openfda["faers_pairs"])
    labels = pd.DataFrame(
        [
            {
                "set_id": label["set_id"],
                "generic_name": label["generic_name"],
                "boxed_warning": label.get("boxed_warning", ""),
                "contraindications_text": label.get("contraindications_text", ""),
                "warnings_text": label.get("warnings_text", ""),
                "drug_interactions_text": label.get("drug_interactions_text", ""),
                "provenance": label.get("provenance", "SYNTHETIC_FIXTURE"),
            }
            for label in openfda["labels"]
        ]
    )
    enzymes = pd.DataFrame(
        [
            {
                "set_id": label["set_id"],
                "generic_name": label["generic_name"],
                "enzyme": row["enzyme"],
                "mechanism": row["mechanism"],
                "pathway_weight": row["pathway_weight"],
                "weight_basis": row.get("weight_basis", ""),
                "evidence_text": row.get("evidence_text", ""),
                "assertion_source": row.get("assertion_source", label.get("provenance", "")),
            }
            for label in openfda["labels"]
            for row in label["clinical_pharmacology_cyp450"]
        ]
    )
    phyto = pd.DataFrame(
        [
            {
                "phytochemical_id": c["phytochemical_id"],
                "name": c["name"],
                "canonical_smiles": c["canonical_smiles"],
                "botanical_name": plant["botanical_name"],
                "plant_part": plant.get("plant_part"),
                "common_names": "|".join(plant.get("common_names", [])),
            }
            for plant in imppat["plants"]
            for c in plant["compounds"]
        ]
    )

    tables = {
        "hemonc_regimens": regimens,
        "hemonc_conditions": conditions,
        "faers_pairs": faers,
        "openfda_labels": labels,
        "openfda_drug_enzymes": enzymes,
        "imppat_phytochemicals": phyto,
    }
    for name, df in tables.items():
        df.to_parquet(p / f"{name}.parquet", index=False)

    if settings.duckdb_path.exists():
        settings.duckdb_path.unlink()
    con = duckdb.connect(str(settings.duckdb_path))
    for name in tables:
        con.execute(
            f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM read_parquet('{p / f'{name}.parquet'}')"
        )
    con.close()
    log.info("wrote %d Parquet tables + DuckDB store", len(tables))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild-fixtures", action="store_true")
    ap.add_argument("--refetch-openfda", action="store_true")
    args = ap.parse_args()
    ingest(rebuild_fixtures=args.rebuild_fixtures, refetch_openfda=args.refetch_openfda)
