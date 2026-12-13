"""Vector 2 - the Shortage Mutator.

When a drug in the proposed regimen is out of stock, this searches the regimen
catalogue for alternatives that treat the same cancer condition, excludes any
that need a drug that is also out of stock, and ranks what is left by the
specification's survival-penalty formula:

    Penalty = 0.45*IntentGap + 0.35*EvidenceGap + 0.20*ToxicityDelta

    IntentGap     0 when the candidate's treatment intent matches the proposed
                  regimen's, else 1.
    EvidenceGap   1 - min(1, log(1 + studies_candidate) / log(1 + studies_proposed)).
    ToxicityDelta the count of new Vector 1 and Vector 3 warnings the candidate
                  raises that the proposed regimen did not, normalised by the
                  cap below.

A lower penalty is a closer substitute. The ranking is a triage aid; it is not
a claim about survival for any individual patient.

Regimen metadata in this build comes from a labelled synthetic fixture, because
the HemOnc Dataverse download is gated behind a Guestbook form that only the
user can fill in. Every substitute therefore carries its own provenance, and the
study counts are explicitly not real HemOnc counts.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any

from app.schemas.redteam import (
    PatientProfile,
    PenaltyBreakdown,
    ShortageSubstitute,
)

log = logging.getLogger(__name__)

W_INTENT = 0.45
W_EVIDENCE = 0.35
W_TOXICITY = 0.20
TOXICITY_DELTA_CAP = 5  # new warnings at which ToxicityDelta saturates at 1.0
MAX_SUBSTITUTES = 5


@dataclass
class MutatorResult:
    substitutes: list[ShortageSubstitute] = field(default_factory=list)
    unresolved: list[str] = field(default_factory=list)
    candidates_considered: int = 0
    excluded_for_stockout: list[str] = field(default_factory=list)
    excluded_for_contraindication: list[str] = field(default_factory=list)


def intent_gap(proposed_intent: str, candidate_intent: str) -> float:
    return 0.0 if proposed_intent == candidate_intent else 1.0


def evidence_gap(studies_candidate: int, studies_proposed: int) -> float:
    """1 - min(1, log(1+cand) / log(1+orig)); 0 when the original has no studies."""
    denom = math.log(1 + max(studies_proposed, 0))
    if denom <= 0:
        return 0.0
    ratio = math.log(1 + max(studies_candidate, 0)) / denom
    return round(1.0 - min(1.0, ratio), 4)


def toxicity_delta(new_warning_count: int) -> float:
    return round(min(1.0, max(new_warning_count, 0) / TOXICITY_DELTA_CAP), 4)


def penalty_score(ig: float, eg: float, td: float) -> float:
    return round(W_INTENT * ig + W_EVIDENCE * eg + W_TOXICITY * td, 4)


def _regimen_nodes(kg) -> dict[str, dict[str, Any]]:
    return {n: d for n, d in kg.nodes(data=True) if d.get("kind") == "Regimen"}


def _regimen_drugs(kg, regimen_id: str) -> list[str]:
    drugs = []
    for _, target, data in kg.out_edges(regimen_id, data=True):
        if data.get("rel") == "CONTAINS":
            drugs.append(kg.nodes[target].get("name") or target.split(":", 1)[-1])
    return sorted(drugs)


def _regimens_for_condition(kg, condition_id: str) -> list[str]:
    out = []
    for source, target, data in kg.in_edges(condition_id, data=True):
        if data.get("rel") == "TREATED_BY":
            out.append(source)
    # TREATED_BY is stored condition -> regimen in this graph; cover both directions.
    for _, target, data in kg.out_edges(condition_id, data=True):
        if data.get("rel") == "TREATED_BY":
            out.append(target)
    return sorted(set(out))


def mutate(
    kg,
    patient: PatientProfile,
    proposed_regimen_id: str,
    stockout_drugs: list[str],
    assess,
) -> MutatorResult:
    """`assess(drugs) -> (warning_count, has_hard_contraindication)` is supplied by
    the caller, so that both the toxicity term and the contraindication exclusion
    are measured with the same Vector 1 and Vector 3 engines that judged the
    proposed regimen."""
    result = MutatorResult()
    if not stockout_drugs:
        return result

    if proposed_regimen_id not in kg:
        result.unresolved.append(
            f"Substitutes were not searched: regimen {proposed_regimen_id} is not in the catalogue"
        )
        return result

    proposed = kg.nodes[proposed_regimen_id]
    proposed_drugs = _regimen_drugs(kg, proposed_regimen_id)
    stockout = {d.strip().lower() for d in stockout_drugs if d.strip()}
    affected = sorted(d for d in proposed_drugs if d.lower() in stockout)
    if not affected:
        result.unresolved.append(
            "No substitutes were searched: none of the drugs reported out of stock "
            f"({', '.join(sorted(stockout))}) is in the proposed regimen"
        )
        return result

    baseline_warnings, _ = assess(proposed_drugs)
    proposed_studies = int(proposed.get("studies") or 0)
    proposed_intent = proposed.get("intent") or "unknown"

    condition_id = patient.cancer_condition_id
    all_for_condition = [
        r for r in _regimens_for_condition(kg, condition_id) if r != proposed_regimen_id
    ]
    if not all_for_condition:
        result.unresolved.append(
            f"No alternative regimen for {condition_id} is in the catalogue, so no "
            "substitute could be offered"
        )
        return result

    # The specification searches the same condition and treatment line. Where that
    # leaves nothing, the search widens to the condition's other lines and says so,
    # rather than returning nothing at all.
    line = (patient.treatment_line or "").strip().lower()
    same_line = [r for r in all_for_condition if (kg.nodes[r].get("treatment_line") or "").lower() == line]
    if same_line:
        candidates = same_line
    else:
        candidates = all_for_condition
        result.unresolved.append(
            f"No alternative {patient.treatment_line} regimen for this condition is in the "
            "catalogue, so substitutes from its other treatment lines were ranked instead"
        )

    rows: list[tuple[float, ShortageSubstitute]] = []
    for cand_id in candidates:
        cand = kg.nodes[cand_id]
        cand_drugs = _regimen_drugs(kg, cand_id)
        result.candidates_considered += 1

        blocked = sorted(d for d in cand_drugs if d.lower() in stockout)
        if blocked:
            result.excluded_for_stockout.append(
                f"{cand.get('name') or cand_id} (needs {', '.join(blocked)})"
            )
            continue

        cand_warnings, hard_contraindication = assess(cand_drugs)
        if hard_contraindication:
            result.excluded_for_contraindication.append(
                f"{cand.get('name') or cand_id} (raises a critical warning for this patient)"
            )
            continue
        new_warnings = max(0, cand_warnings - baseline_warnings)

        ig = intent_gap(proposed_intent, cand.get("intent") or "unknown")
        eg = evidence_gap(int(cand.get("studies") or 0), proposed_studies)
        td = toxicity_delta(new_warnings)
        score = penalty_score(ig, eg, td)

        ref = cand.get("concept_id") or cand_id
        rows.append(
            (
                score,
                ShortageSubstitute(
                    regimen_id=cand_id,
                    regimen_name=cand.get("name") or cand_id,
                    drugs=cand_drugs,
                    penalty_score=score,
                    penalty_breakdown=PenaltyBreakdown(
                        intent_gap=ig, evidence_gap=eg, toxicity_delta=td
                    ),
                    evidence_studies=int(cand.get("studies") or 0),
                    evidence_studies_provenance=(
                        cand.get("studies_provenance") or cand.get("provenance") or "unknown"
                    ),
                    treatment_line=cand.get("treatment_line") or "unknown",
                    intent=cand.get("intent") or "unknown",
                    stock_safe=True,
                    new_warning_count=new_warnings,
                    evidence_refs=[f"hemonc:{ref}"],
                ),
            )
        )

    rows.sort(key=lambda r: (r[0], r[1].regimen_name))
    result.substitutes = [sub for _, sub in rows[:MAX_SUBSTITUTES]]
    if not result.substitutes:
        result.unresolved.append(
            "Every alternative regimen for this condition was ruled out: "
            f"{len(result.excluded_for_stockout)} need a drug that is out of stock and "
            f"{len(result.excluded_for_contraindication)} raise a critical warning for "
            "this patient"
        )
    return result
