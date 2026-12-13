"""Ingests the real HemOnc CC BY subset the user downloaded.

What this subset contains, confirmed against the Dataverse file listing for
doi:10.7910/DVN/9CY9C6 and the HemOncKB README 2.1:

    ccby_concepts.csv   7,214 concepts: Brand Name, Component (drug),
                        Component Class, Condition, Year, Route
    ccby_rels.csv       36,892 relationships: Maps to, Has brand name, Is a,
                        Has FDA indication, Has route, Was FDA approved yr,
                        Has major class, Has minor class, May have route,
                        Has biosimilar
    ccby_synonyms.csv   10,012 synonyms

What it does NOT contain, and this matters for Vector 2:

    There is no Regimen concept class and no regimen-to-component relationship,
    so the multi-drug protocols (TPF, FOLFIRI and the rest) are not here. Nor
    are the `studies` and `study_results` tables that the EvidenceGap term needs.
    Both live in "HemOncKB additional tables.zip" inside the full HemOncKB
    dataset (doi:10.7910/DVN/FPO4HB), which is behind the Dataverse Guestbook.

So this module upgrades what the subset really supports - drug identity,
drug classes, FDA indications, approval years, brand names and condition
identity with ICD mappings - and leaves the regimen groupings and study counts
as a labelled fixture, which stays labelled.

Run with:  python -m app.kg.ingest_hemonc
"""

from __future__ import annotations

import csv
import json
import logging
from collections import defaultdict
from pathlib import Path
from typing import Any

from app.config import settings

log = logging.getLogger(__name__)

HEMONC_DIR = settings.raw_dir / "hemonc_ccby"
CONCEPTS_GLOB = "*.ccby_concepts.csv"
RELS_GLOB = "*.ccby_rels.csv"
SYNONYMS_GLOB = "*.ccby_synonyms.csv"

REAL = "real_download"
CCBY_DOI = "doi:10.7910/DVN/9CY9C6"
FULL_DOI = "doi:10.7910/DVN/FPO4HB"

# Conditions the regimen fixture names, mapped to their HemOnc concept names.
# Only exact HemOnc names are used; anything that does not match stays unmapped
# and is reported, rather than being matched approximately.
# Each value is (HemOnc concept name, how the real concept relates to the
# fixture's own label). "exact" means the two name the same thing; "broader"
# means HemOnc's nearest real concept covers more than the fixture label does,
# which is recorded on the node rather than glossed over.
FIXTURE_CONDITION_TO_HEMONC = {
    "cond:oral_scc": ("Head and neck cancer", "broader"),
    "cond:gallbladder_ca": ("Gallbladder cancer", "exact"),
    "cond:breast_ca": ("Breast cancer", "exact"),
    "cond:ovarian_ca": ("Ovarian cancer", "exact"),
    "cond:colorectal_ca": ("Colorectal cancer", "exact"),
    "cond:gastric_ca": ("Gastric cancer", "exact"),
    "cond:esophageal_ca": ("Esophageal cancer", "exact"),
    "cond:cervical_ca": ("Cervical cancer", "exact"),
    "cond:aml": ("Acute myeloid leukemia", "exact"),
    "cond:all": ("Acute lymphoblastic leukemia", "exact"),
    "cond:cml": ("Chronic myeloid leukemia", "exact"),
    "cond:nhl_dlbcl": ("Diffuse large B-cell lymphoma", "exact"),
    "cond:nsclc": ("Non-small cell lung cancer", "exact"),
}


def _one(pattern: str) -> Path | None:
    hits = sorted(HEMONC_DIR.glob(pattern))
    return hits[-1] if hits else None


def available() -> bool:
    return bool(_one(CONCEPTS_GLOB) and _one(RELS_GLOB))


def load_tables() -> dict[str, Any]:
    concepts_path, rels_path = _one(CONCEPTS_GLOB), _one(RELS_GLOB)
    synonyms_path = _one(SYNONYMS_GLOB)
    if not concepts_path or not rels_path:
        raise FileNotFoundError(f"no HemOnc CC BY tables under {HEMONC_DIR}")

    with concepts_path.open(newline="") as fh:
        concepts = list(csv.DictReader(fh))
    with rels_path.open(newline="") as fh:
        rels = list(csv.DictReader(fh))
    synonyms: list[dict[str, str]] = []
    if synonyms_path:
        with synonyms_path.open(newline="") as fh:
            synonyms = list(csv.DictReader(fh))

    by_class: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
    for row in concepts:
        if row.get("invalid_reason"):
            continue
        by_class[row["concept_class_id"]][row["concept_code"]] = row

    rels_by_type: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rels:
        rels_by_type[row["relationship_id"]].append(row)

    synonyms_by_code: dict[str, list[str]] = defaultdict(list)
    for row in synonyms:
        synonyms_by_code[row["synonym_concept_code"]].append(row["synonym_name"])

    return {
        "files": {
            "concepts": concepts_path.name,
            "rels": rels_path.name,
            "synonyms": synonyms_path.name if synonyms_path else None,
        },
        "counts": {
            "concepts": len(concepts),
            "rels": len(rels),
            "synonyms": len(synonyms),
        },
        "by_class": dict(by_class),
        "rels_by_type": dict(rels_by_type),
        "synonyms_by_code": dict(synonyms_by_code),
        "concept_class_counts": {k: len(v) for k, v in sorted(by_class.items())},
        "relationship_counts": {k: len(v) for k, v in sorted(rels_by_type.items())},
    }


def _index_by_name(concepts: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
    return {row["concept_name"].strip().lower(): row for row in concepts.values()}


def enrich_graph(b, tables: dict[str, Any]) -> dict[str, Any]:
    """Upgrades drug and condition nodes with real HemOnc identity.

    `b` is a KGBuilder. Fixture content is not deleted where the subset cannot
    replace it; it is marked for what it is.
    """
    g = b.g
    components = tables["by_class"].get("Component", {})
    conditions = tables["by_class"].get("Condition", {})
    brand_names = tables["by_class"].get("Brand Name", {})
    classes = tables["by_class"].get("Component Class", {})
    years = tables["by_class"].get("Year", {})

    comp_by_name = _index_by_name(components)
    cond_by_name = _index_by_name(conditions)

    # Synonyms let a drug match under an alternative international name.
    comp_by_synonym: dict[str, str] = {}
    for code, names in tables["synonyms_by_code"].items():
        if code in components:
            for name in names:
                comp_by_synonym.setdefault(name.strip().lower(), code)

    brands_for: dict[str, list[str]] = defaultdict(list)
    for row in tables["rels_by_type"].get("Has brand name", []):
        brand = brand_names.get(row["concept_code_2"])
        if brand:
            brands_for[row["concept_code_1"]].append(brand["concept_name"])

    major_class: dict[str, list[str]] = defaultdict(list)
    minor_class: dict[str, list[str]] = defaultdict(list)
    for rel, sink in (("Has major class", major_class), ("Has minor class", minor_class)):
        for row in tables["rels_by_type"].get(rel, []):
            cls = classes.get(row["concept_code_2"])
            if cls:
                sink[row["concept_code_1"]].append(cls["concept_name"])

    approval_year: dict[str, str] = {}
    for row in tables["rels_by_type"].get("Was FDA approved yr", []):
        year = years.get(row["concept_code_2"])
        if year:
            approval_year.setdefault(row["concept_code_1"], year["concept_name"])

    indications: dict[str, list[str]] = defaultdict(list)
    for row in tables["rels_by_type"].get("Has FDA indication", []):
        cond = conditions.get(row["concept_code_2"])
        if cond:
            indications[row["concept_code_1"]].append(cond["concept_name"])

    # External vocabulary mappings, for condition identity.
    maps_to: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for row in tables["rels_by_type"].get("Maps to", []):
        maps_to[row["concept_code_1"]].append((row["vocabulary_id_2"], row["concept_code_2"]))

    report: dict[str, Any] = {
        "source": CCBY_DOI,
        "files": tables["files"],
        "table_counts": tables["counts"],
        "concept_class_counts": tables["concept_class_counts"],
        "relationship_counts": tables["relationship_counts"],
        "drugs_matched": [],
        "drugs_unmatched": [],
        "conditions_matched": [],
        "conditions_unmatched": [],
        "fda_indication_edges": 0,
    }

    # --- drugs -------------------------------------------------------------
    for node, data in list(g.nodes(data=True)):
        if data.get("kind") != "ChemoDrug":
            continue
        name = (data.get("name") or "").strip().lower()
        code = None
        row = comp_by_name.get(name)
        if row:
            code = row["concept_code"]
        elif name in comp_by_synonym:
            code = comp_by_synonym[name]
            row = components[code]
        if not code or not row:
            report["drugs_unmatched"].append(data.get("name"))
            continue

        data["hemonc_concept_code"] = code
        data["hemonc_concept_name"] = row["concept_name"]
        data["hemonc_provenance"] = REAL
        data["hemonc_source"] = CCBY_DOI
        if brands_for.get(code):
            data["brand_names"] = sorted(set(brands_for[code]))
        if major_class.get(code):
            data["drug_major_class"] = sorted(set(major_class[code]))
        if minor_class.get(code):
            data["drug_minor_class"] = sorted(set(minor_class[code]))
        if approval_year.get(code):
            data["fda_approval_year"] = approval_year[code]
        if indications.get(code):
            data["fda_indications"] = sorted(set(indications[code]))
        report["drugs_matched"].append(data.get("name"))

    # --- conditions --------------------------------------------------------
    for node, (hemonc_name, precision) in FIXTURE_CONDITION_TO_HEMONC.items():
        if node not in g:
            continue
        row = cond_by_name.get(hemonc_name.strip().lower())
        if not row:
            report["conditions_unmatched"].append(
                {"node": node, "looked_for": hemonc_name, "reason": "no HemOnc concept of that name"}
            )
            continue
        code = row["concept_code"]
        g.nodes[node]["hemonc_concept_code"] = code
        g.nodes[node]["hemonc_concept_name"] = row["concept_name"]
        g.nodes[node]["hemonc_provenance"] = REAL
        g.nodes[node]["hemonc_source"] = CCBY_DOI
        g.nodes[node]["hemonc_mapping_precision"] = precision
        mappings = sorted({f"{vocab}:{ext}" for vocab, ext in maps_to.get(code, [])})
        if mappings:
            g.nodes[node]["external_codes"] = mappings
        report["conditions_matched"].append(
            {
                "node": node,
                "fixture_label": g.nodes[node].get("name"),
                "hemonc_concept_name": row["concept_name"],
                "concept_code": code,
                "mapping_precision": precision,
            }
        )

    # --- real FDA indication edges ----------------------------------------
    code_to_condition_node = {
        entry["concept_code"]: entry["node"] for entry in report["conditions_matched"]
    }
    for node, data in g.nodes(data=True):
        if data.get("kind") != "ChemoDrug":
            continue
        code = data.get("hemonc_concept_code")
        if not code:
            continue
        for row in tables["rels_by_type"].get("Has FDA indication", []):
            if row["concept_code_1"] != code:
                continue
            target = code_to_condition_node.get(row["concept_code_2"])
            if not target:
                continue
            g.add_edge(
                node,
                target,
                key=f"HAS_FDA_INDICATION::{target}",
                rel="HAS_FDA_INDICATION",
                source=f"hemonc:{CCBY_DOI}",
                assertion_source=REAL,
                evidence_text=(
                    f"HemOnc records an FDA indication for "
                    f"{data.get('hemonc_concept_name')} in "
                    f"{conditions[row['concept_code_2']]['concept_name']}."
                ),
            )
            report["fda_indication_edges"] += 1

    return report


def write_catalog_tables(tables: dict[str, Any]) -> dict[str, int]:
    """Writes the real HemOnc drugs and conditions for the catalogue endpoints.

    These go to Parquet and DuckDB rather than into the graph, because the graph
    is about the 49 drugs the labels cover, while the catalogue should offer the
    real vocabulary: every HemOnc drug, with its brand names, for the concurrent
    medication field, and every HemOnc condition with its external codes.
    """
    import duckdb
    import pandas as pd

    components = tables["by_class"].get("Component", {})
    conditions = tables["by_class"].get("Condition", {})
    brand_names = tables["by_class"].get("Brand Name", {})

    brands_for: dict[str, list[str]] = defaultdict(list)
    for row in tables["rels_by_type"].get("Has brand name", []):
        brand = brand_names.get(row["concept_code_2"])
        if brand:
            brands_for[row["concept_code_1"]].append(brand["concept_name"])

    maps_to: dict[str, list[str]] = defaultdict(list)
    for row in tables["rels_by_type"].get("Maps to", []):
        maps_to[row["concept_code_1"]].append(f"{row['vocabulary_id_2']}:{row['concept_code_2']}")

    drugs_df = pd.DataFrame(
        [
            {
                "concept_code": code,
                "name": row["concept_name"],
                "brand_names": "; ".join(sorted(set(brands_for.get(code, [])))),
                "synonyms": "; ".join(sorted(set(tables["synonyms_by_code"].get(code, [])))),
                "valid_start_date": row.get("valid_start_date"),
                "provenance": REAL,
                "source": CCBY_DOI,
            }
            for code, row in sorted(components.items())
        ]
    )
    conditions_df = pd.DataFrame(
        [
            {
                "concept_code": code,
                "name": row["concept_name"],
                "external_codes": "; ".join(sorted(set(maps_to.get(code, [])))),
                "synonyms": "; ".join(sorted(set(tables["synonyms_by_code"].get(code, [])))),
                "provenance": REAL,
                "source": CCBY_DOI,
            }
            for code, row in sorted(conditions.items())
        ]
    )

    drugs_path = settings.processed_dir / "hemonc_drugs.parquet"
    conditions_path = settings.processed_dir / "hemonc_conditions.parquet"
    drugs_df.to_parquet(drugs_path, index=False)
    conditions_df.to_parquet(conditions_path, index=False)

    con = duckdb.connect(str(settings.duckdb_path))
    con.execute(
        f"CREATE OR REPLACE TABLE hemonc_drugs AS SELECT * FROM read_parquet('{drugs_path}')"
    )
    con.execute(
        "CREATE OR REPLACE TABLE hemonc_conditions AS "
        f"SELECT * FROM read_parquet('{conditions_path}')"
    )
    con.close()
    log.info("catalogue: %d drugs, %d conditions", len(drugs_df), len(conditions_df))
    return {"hemonc_drugs": len(drugs_df), "hemonc_conditions": len(conditions_df)}


def studies_available(tables: dict[str, Any]) -> dict[str, Any]:
    """Says plainly whether real study counts for EvidenceGap are present."""
    has_studies_table = any(
        "stud" in (name or "").lower() for name in tables["files"].values() if name
    )
    return {
        "real_study_counts_present": has_studies_table,
        "detail": (
            "The CC BY subset holds only the three core OMOP tables. The `studies` and "
            "`study_results` tables that would give a real study count per regimen are in "
            f"'HemOncKB additional tables.zip' in the full HemOncKB dataset ({FULL_DOI}), "
            "which Dataverse gates behind its Guestbook form. So the EvidenceGap term in "
            "the Vector 2 penalty still runs on the labelled fixture's study counts, and "
            "every substitute reports evidence_studies_provenance as SYNTHETIC_FIXTURE."
        ),
    }


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    tables = load_tables()
    print(json.dumps({
        "files": tables["files"],
        "counts": tables["counts"],
        "concept_class_counts": tables["concept_class_counts"],
        "relationship_counts": tables["relationship_counts"],
        "studies": studies_available(tables),
    }, indent=2))


if __name__ == "__main__":
    main()
