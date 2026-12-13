"""Compiles the unified safety Knowledge Graph (NetworkX MultiDiGraph).

Node kinds : CancerCondition, Regimen, ChemoDrug, MetabolicEnzyme, IndianHerb,
             Phytochemical
Edge rels  : TREATED_BY, CONTAINS, METABOLIZED_BY, CONTAINS_COMPOUND, INHIBITS

Drug identifiers are lowercase generic INN names; enzyme nodes are HGNC symbols.
"""

from __future__ import annotations

import json
import logging
import pickle
import re
from collections import Counter
from typing import Any

import networkx as nx

from app.config import settings

log = logging.getLogger(__name__)

NODE_KINDS = (
    "CancerCondition",
    "Regimen",
    "ChemoDrug",
    "MetabolicEnzyme",
    "IndianHerb",
    "Phytochemical",
)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")


def drug_id(name: str) -> str:
    return f"drug:{slug(name)}"


def enzyme_id(symbol: str) -> str:
    return f"enz:{symbol.upper()}"


def herb_id(botanical: str) -> str:
    return f"herb:{slug(botanical)}"


def chem_id(phytochemical_id: str) -> str:
    return f"chem:{phytochemical_id}"


class KGBuilder:
    def __init__(self) -> None:
        self.g = nx.MultiDiGraph()
        self.provenance: dict[str, str] = {}

    # ------------------------------------------------------------- sources
    def add_hemonc(self, payload: dict[str, Any], provenance: str) -> None:
        self.provenance["hemonc"] = provenance
        for cond in payload["conditions"]:
            self.g.add_node(
                cond["id"],
                kind="CancerCondition",
                name=cond["name"],
                site=cond.get("site"),
                provenance=provenance,
            )
        for reg in payload["regimens"]:
            self.g.add_node(
                reg["regimen_id"],
                kind="Regimen",
                name=reg["name"],
                concept_id=reg["concept_id"],
                treatment_line=reg["treatment_line"],
                intent=reg["intent"],
                studies=reg["studies"],
                studies_provenance=reg.get("studies_provenance", provenance),
                provenance=provenance,
            )
            self.g.add_edge(
                reg["condition_id"],
                reg["regimen_id"],
                key="TREATED_BY",
                rel="TREATED_BY",
                line=reg["treatment_line"],
                intent=reg["intent"],
                studies=reg["studies"],
                source=reg["concept_id"],
            )
            for i, d in enumerate(reg["component_drugs"]):
                did = drug_id(d)
                if did not in self.g:
                    self.g.add_node(did, kind="ChemoDrug", name=d, provenance=provenance)
                self.g.add_edge(
                    reg["regimen_id"],
                    did,
                    key=f"CONTAINS::{did}",
                    rel="CONTAINS",
                    role="backbone" if i == 0 else "component",
                    source=reg["concept_id"],
                )

    def add_openfda(self, payload: dict[str, Any], provenance: str) -> None:
        self.provenance["openfda"] = provenance
        for enz in ("CYP3A4", "CYP2D6", "CYP2C9", "CYP2C19", "CYP1A2"):
            self.g.add_node(enzyme_id(enz), kind="MetabolicEnzyme", symbol=enz, panel=True)
        for label in payload["labels"]:
            did = drug_id(label["generic_name"])
            if did not in self.g:
                self.g.add_node(
                    did, kind="ChemoDrug", name=label["generic_name"], provenance=provenance
                )
            self.g.nodes[did]["openfda_set_id"] = label["set_id"]
            self.g.nodes[did]["boxed_warning"] = label.get("boxed_warning", "")
            # The node may have been minted by the regimen fixture. Once a real
            # label is attached, the drug's own record is no longer a fixture.
            self.g.nodes[did]["provenance"] = label.get("provenance", provenance)
            for row in label["clinical_pharmacology_cyp450"]:
                if row["mechanism"] == "unspecified":
                    # CYP450 mentioned on the label with no stated mechanism:
                    # kept as context on the drug node, never a typed edge.
                    self.g.nodes[did].setdefault("cyp450_mentioned_unspecified", []).append(
                        {"enzyme": row["enzyme"], "evidence_text": row.get("evidence_text", "")}
                    )
                    continue
                eid = enzyme_id(row["enzyme"])
                if eid not in self.g:
                    self.g.add_node(
                        eid, kind="MetabolicEnzyme", symbol=row["enzyme"].upper(), panel=False
                    )
                self.g.add_edge(
                    did,
                    eid,
                    key=f"METABOLIZED_BY::{eid}::{row['mechanism']}",
                    rel="METABOLIZED_BY",
                    mechanism=row["mechanism"],
                    pathway_weight=row["pathway_weight"],
                    source=label["set_id"],
                    assertion_source=row.get(
                        "assertion_source", label.get("provenance", provenance)
                    ),
                    weight_basis=row.get("weight_basis", ""),
                    evidence_text=row.get("evidence_text", ""),
                    evidence_field=row.get("evidence_field", ""),
                )

    def add_imppat(self, payload: dict[str, Any], provenance: str) -> None:
        self.provenance["imppat"] = provenance
        for plant in payload["plants"]:
            hid = herb_id(plant["botanical_name"])
            self.g.add_node(
                hid,
                kind="IndianHerb",
                botanical_name=plant["botanical_name"],
                common_names=plant.get("common_names", []),
                plant_part=plant.get("plant_part"),
                provenance=provenance,
            )
            for comp in plant["compounds"]:
                cid = chem_id(comp["phytochemical_id"])
                self.g.add_node(
                    cid,
                    kind="Phytochemical",
                    name=comp["name"],
                    canonical_smiles=comp["canonical_smiles"],
                    molecular_formula=comp.get("molecular_formula"),
                    phytochemical_id=comp["phytochemical_id"],
                    provenance=provenance,
                )
                self.g.add_edge(
                    hid,
                    cid,
                    key=f"CONTAINS_COMPOUND::{cid}",
                    rel="CONTAINS_COMPOUND",
                    plant_part=plant.get("plant_part"),
                    common_names=plant.get("common_names", []),
                    source=comp["phytochemical_id"],
                )

    def add_inhibition_edges(self, scores: list[dict[str, Any]], threshold: float = 0.65) -> int:
        """INHIBITS edges from the Phase 2 offline batch scoring.

        A row flagged ``positive_control`` is inserted regardless of threshold:
        its clinical authority is the specification, cited in ``assertion_source``.
        The ``prob`` attribute always carries the model's own output.
        """
        added = 0
        for row in scores:
            is_control = bool(row.get("positive_control"))
            if row["probability"] < threshold and not is_control:
                continue
            cid = chem_id(row["phytochemical_id"])
            eid = enzyme_id(row["enzyme"])
            if cid not in self.g or eid not in self.g:
                continue
            self.g.add_edge(
                cid,
                eid,
                key=f"INHIBITS::{eid}",
                rel="INHIBITS",
                prob=round(float(row["probability"]), 4),
                model=row["model_version"],
                source=row.get("assertion_source") or row["model_version"],
                positive_control=is_control,
                assertion_source=row.get("assertion_source", row["model_version"]),
                spec_quote=row.get("spec_quote"),
                above_model_threshold=bool(row["probability"] >= threshold),
            )
            added += 1
        return added

    # ------------------------------------------------------------- output
    def summary(self) -> dict[str, Any]:
        kinds = Counter(d.get("kind", "unknown") for _, d in self.g.nodes(data=True))
        rels = Counter(d.get("rel", "unknown") for _, _, d in self.g.edges(data=True))
        return {
            "nodes": self.g.number_of_nodes(),
            "edges": self.g.number_of_edges(),
            "node_kinds": dict(sorted(kinds.items())),
            "edge_rels": dict(sorted(rels.items())),
            "provenance": self.provenance,
        }

    def save(self) -> dict[str, Any]:
        settings.processed_dir.mkdir(parents=True, exist_ok=True)
        with settings.kg_path.open("wb") as fh:
            pickle.dump(self.g, fh, protocol=pickle.HIGHEST_PROTOCOL)
        s = self.summary()
        settings.kg_summary_path.write_text(json.dumps(s, indent=2))
        log.info("saved KG -> %s (%d nodes / %d edges)", settings.kg_path, s["nodes"], s["edges"])
        return s


def load_kg() -> nx.MultiDiGraph:
    with settings.kg_path.open("rb") as fh:
        return pickle.load(fh)


def save_kg(g: nx.MultiDiGraph, provenance: dict[str, str] | None = None) -> dict[str, Any]:
    b = KGBuilder()
    b.g = g
    if provenance:
        b.provenance = provenance
    return b.save()
