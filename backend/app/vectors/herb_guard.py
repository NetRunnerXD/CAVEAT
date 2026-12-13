"""Vector 3 - the Desi Herb-Chemo Sabotage Guardian.

Walks the three-hop path

    IndianHerb --CONTAINS_COMPOUND--> Phytochemical --INHIBITS--> MetabolicEnzyme
                                                                        ^
                                                 ChemoDrug --METABOLIZED_BY--+

and scores every path the patient's herbs open onto the regimen's drugs:

    Risk(h, d) = max over compounds c in h, enzymes e of d
                 [ P_inhib(c, e) * W_enzyme(d, e) ]

W_enzyme is 1.0 for a primary clearance pathway and 0.6 for a minor one, taken
from the drug's own label text, not assumed.

Two failure modes, both at p >= 0.75:

    TOXICITY_AMPLIFICATION   the enzyme clears the drug, so inhibiting it raises
                             exposure to the parent drug.
    EFFICACY_NEUTRALIZATION  the enzyme activates a prodrug, so inhibiting it
                             starves the patient of the active metabolite.

Herb and phytochemical records in this build come from a labelled synthetic
fixture, because the IMPPAT download is behind a bot challenge that this build
does not work around. The inhibition probabilities come from the Phase 2 models,
which were trained on the real PubChem AID 1851 bioassay. Both facts travel with
every alert.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from app.schemas.redteam import (
    EvidenceRef,
    GraphEdge,
    GraphNode,
    HerbSabotageAlert,
    SabotageSubgraph,
)

log = logging.getLogger(__name__)

CRITICAL_PROB = 0.75
ALERT_PROB = 0.65
PRIMARY_WEIGHT = 1.0
MINOR_WEIGHT = 0.6

MECHANISM_TO_FAILURE = {
    "clearance_substrate": "TOXICITY_AMPLIFICATION",
    "prodrug_activation": "EFFICACY_NEUTRALIZATION",
}


@dataclass
class HerbGuardResult:
    alerts: list[HerbSabotageAlert] = field(default_factory=list)
    subgraph: SabotageSubgraph = field(default_factory=SabotageSubgraph)
    unresolved: list[str] = field(default_factory=list)
    herbs_resolved: list[str] = field(default_factory=list)
    paths_examined: int = 0


def resolve_herb(kg, herb_index: dict[str, str], name: str) -> str | None:
    """Matches a botanical name, a common name or a node id."""
    key = name.strip().lower()
    if key in herb_index:
        return herb_index[key]
    if key in kg and kg.nodes[key].get("kind") == "IndianHerb":
        return key
    for node, data in kg.nodes(data=True):
        if data.get("kind") != "IndianHerb":
            continue
        if key == (data.get("botanical_name") or "").lower():
            return node
        if key in {c.lower() for c in data.get("common_names", [])}:
            return node
    return None


def _drug_enzyme_edges(kg, drug_node: str):
    for _, enzyme, data in kg.out_edges(drug_node, data=True):
        if data.get("rel") == "METABOLIZED_BY":
            yield enzyme, data


def _severity(prob: float, weight: float, risk: float) -> str:
    if prob >= CRITICAL_PROB and weight >= PRIMARY_WEIGHT:
        return "CRITICAL"
    if risk >= 0.55:
        return "HIGH"
    return "MODERATE"


def _pause_guidance(failure_mode: str, herb_label: str, drug: str) -> str:
    if failure_mode == "EFFICACY_NEUTRALIZATION":
        return (
            f"Ask the patient to stop {herb_label} before and during {drug}. While the "
            f"enzyme is inhibited, {drug} may not be converted to its active form, so the "
            "course can look uneventful and still do little."
        )
    return (
        f"Ask the patient to stop {herb_label} before and during {drug}, and watch for "
        f"the toxicities on the {drug} label. With the clearance pathway inhibited, a "
        "standard dose behaves like a larger one."
    )



def _metabolism_evidence(met: dict) -> EvidenceRef:
    """Cite the metabolism step by what actually asserted it.

    Most of these pathways come from a sentence in a real FDA label. One, the
    tamoxifen CYP2D6 activation step, is asserted by the build specification
    itself rather than by a captured label, so it is cited as a specification
    assertion. Calling that a real download would be a lie the drawer would
    repeat.
    """
    asserted = str(met.get("assertion_source") or "real_download")
    if asserted.startswith("spec:"):
        return EvidenceRef(
            ref=asserted,
            kind="spec_assertion",
            provenance="spec",
            text=met.get("spec_quote") or met.get("evidence_text"),
        )
    return EvidenceRef(
        ref=met.get("source") or "openfda",
        kind="openfda_label",
        provenance="real_download",
        text=met.get("evidence_text"),
    )

def guard(
    kg,
    herb_index: dict[str, str],
    patient_herbs: list[str],
    regimen_drugs: list[str],
) -> HerbGuardResult:
    result = HerbGuardResult()
    if not patient_herbs:
        return result

    drug_nodes: dict[str, str] = {}
    for drug in regimen_drugs:
        node = f"drug:{drug.strip().lower().replace(' ', '_')}"
        if node in kg:
            drug_nodes[drug] = node
        else:
            result.unresolved.append(
                f"{drug} is not in the drug catalogue, so herb interactions with it "
                "were not checked"
            )

    nodes: dict[str, GraphNode] = {}
    edges: dict[str, GraphEdge] = {}
    best: dict[tuple[str, str], HerbSabotageAlert] = {}

    for raw_name in patient_herbs:
        herb_node = resolve_herb(kg, herb_index, raw_name)
        if herb_node is None:
            result.unresolved.append(
                f"'{raw_name}' did not match any herb in the catalogue, so it was not checked"
            )
            continue
        herb_data = kg.nodes[herb_node]
        herb_label = herb_data.get("botanical_name") or herb_node
        result.herbs_resolved.append(herb_label)

        compounds = [
            target
            for _, target, data in kg.out_edges(herb_node, data=True)
            if data.get("rel") == "CONTAINS_COMPOUND"
        ]
        if not compounds:
            result.unresolved.append(
                f"{herb_label} has no phytochemicals recorded, so no interaction path "
                "could be walked"
            )
            continue

        for chem in compounds:
            chem_data = kg.nodes[chem]
            for _, enzyme, inh in kg.out_edges(chem, data=True):
                if inh.get("rel") != "INHIBITS":
                    continue
                prob = float(inh.get("prob") or 0.0)
                enzyme_symbol = kg.nodes[enzyme].get("symbol") or enzyme.split(":", 1)[-1]

                for drug, drug_node in drug_nodes.items():
                    for target_enzyme, met in _drug_enzyme_edges(kg, drug_node):
                        if target_enzyme != enzyme:
                            continue
                        result.paths_examined += 1
                        weight = float(met.get("pathway_weight") or 0.0)
                        if weight <= 0:
                            result.unresolved.append(
                                f"{drug} / {enzyme_symbol}: the label states the pathway but "
                                "not whether it is primary or minor, so no path risk was scored"
                            )
                            continue
                        failure_mode = MECHANISM_TO_FAILURE.get(met.get("mechanism", ""))
                        if failure_mode is None:
                            continue

                        risk = round(prob * weight, 4)
                        if prob < ALERT_PROB:
                            continue

                        key = (herb_label, drug)
                        refs = [
                            EvidenceRef(
                                ref=inh.get("assertion_source") or inh.get("model") or "cyp450",
                                kind=(
                                    "spec_assertion"
                                    if inh.get("positive_control")
                                    else "cyp450_model"
                                ),
                                provenance=("spec" if inh.get("positive_control") else "real_download"),
                                text=(
                                    inh.get("spec_quote")
                                    if isinstance(inh.get("spec_quote"), str)
                                    else (
                                        f"{chem_data.get('name')} scored {prob:.3f} for "
                                        f"{enzyme_symbol} inhibition from model "
                                        f"{inh.get('model')}, trained on PubChem AID 1851."
                                    )
                                ),
                            ),
                            _metabolism_evidence(met),
                            EvidenceRef(
                                ref=f"imppat:{chem_data.get('phytochemical_id')}",
                                kind="imppat_phytochemical",
                                provenance=chem_data.get("provenance") or "SYNTHETIC_FIXTURE",
                                text=(
                                    f"{herb_label} ({', '.join(herb_data.get('common_names', []))}) "
                                    f"contains {chem_data.get('name')}."
                                ),
                            ),
                        ]
                        alert = HerbSabotageAlert(
                            herb=herb_label,
                            herb_common_names=list(herb_data.get("common_names", [])),
                            phytochemical=chem_data.get("name") or chem,
                            phytochemical_id=chem_data.get("phytochemical_id") or chem,
                            enzyme=enzyme_symbol,
                            target_drug=drug,
                            failure_mode=failure_mode,
                            inhibition_prob=round(prob, 4),
                            enzyme_weight=weight,
                            path_risk_score=risk,
                            severity=_severity(prob, weight, risk),
                            mechanism=(
                                f"{chem_data.get('name')} from {herb_label} inhibits "
                                f"{enzyme_symbol} (p = {prob:.2f}). The {drug} label states that "
                                f"{enzyme_symbol} is "
                                + (
                                    "a primary clearance pathway"
                                    if weight >= PRIMARY_WEIGHT
                                    else "one of several clearance pathways"
                                )
                                + (
                                    f" for {drug}, so inhibiting it raises exposure to {drug}."
                                    if failure_mode == "TOXICITY_AMPLIFICATION"
                                    else f" that activates {drug}, so inhibiting it reduces the "
                                    "active metabolite."
                                )
                            ),
                            pause_guidance=_pause_guidance(failure_mode, herb_label, drug),
                            model_version=str(inh.get("model") or "unknown"),
                            evidence_refs=[r.ref for r in refs],
                            evidence=refs,
                        )
                        if key not in best or alert.path_risk_score > best[key].path_risk_score:
                            best[key] = alert

                        # Graph columns: 0 herb, 1 phytochemical, 2 enzyme, 3 drug.
                        nodes[herb_node] = GraphNode(
                            id=herb_node,
                            kind="IndianHerb",
                            label=herb_label,
                            column=0,
                            provenance=herb_data.get("provenance"),
                        )
                        nodes[chem] = GraphNode(
                            id=chem,
                            kind="Phytochemical",
                            label=chem_data.get("name") or chem,
                            column=1,
                            provenance=chem_data.get("provenance"),
                        )
                        nodes[enzyme] = GraphNode(
                            id=enzyme, kind="MetabolicEnzyme", label=enzyme_symbol, column=2
                        )
                        nodes[drug_node] = GraphNode(
                            id=drug_node,
                            kind="ChemoDrug",
                            label=drug,
                            column=3,
                            provenance=kg.nodes[drug_node].get("provenance"),
                        )
                        edges[f"{herb_node}->{chem}"] = GraphEdge(
                            id=f"{herb_node}->{chem}",
                            source=herb_node,
                            target=chem,
                            rel="CONTAINS_COMPOUND",
                            label="contains",
                        )
                        edges[f"{chem}->{enzyme}"] = GraphEdge(
                            id=f"{chem}->{enzyme}",
                            source=chem,
                            target=enzyme,
                            rel="INHIBITS",
                            label=f"inhibits p={prob:.2f}",
                            failure_mode=failure_mode,
                            probability=round(prob, 4),
                        )
                        edges[f"{drug_node}->{enzyme}"] = GraphEdge(
                            id=f"{drug_node}->{enzyme}",
                            source=drug_node,
                            target=enzyme,
                            rel="METABOLIZED_BY",
                            label=(
                                "primary pathway" if weight >= PRIMARY_WEIGHT else "minor pathway"
                            ),
                        )

    order = {"CRITICAL": 0, "HIGH": 1, "MODERATE": 2}
    result.alerts = sorted(
        best.values(), key=lambda a: (order[a.severity], -a.path_risk_score, a.herb)
    )
    result.subgraph = SabotageSubgraph(nodes=list(nodes.values()), edges=list(edges.values()))
    return result
