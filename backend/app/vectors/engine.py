"""Runs the three vectors and assembles the AdversarialBrief.

Order matters. Vectors 1 and 3 judge the proposed regimen first, because Vector
2 needs their verdict twice over: once as the baseline it compares candidates
against, and once per candidate, to exclude any that raises a critical warning
for this patient and to measure the toxicity term.

The LLM verifier runs last and sees only what the deterministic vectors found.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.config import get_settings
from app.schemas.redteam import (
    AnalyzeRequest,
    DataProvenanceNotice,
    RedTeamResponse,
)
from app.vectors import herb_guard, llm_verifier, mutator, prosecutor

log = logging.getLogger(__name__)

RISK_ORDER = ["CLEAR", "MODERATE", "HIGH", "CRITICAL"]


def _regimen_drugs(kg, regimen_id: str) -> list[str]:
    if regimen_id not in kg:
        return []
    return sorted(
        kg.nodes[target].get("name") or target.split(":", 1)[-1]
        for _, target, data in kg.out_edges(regimen_id, data=True)
        if data.get("rel") == "CONTAINS"
    )


def _overall_risk(severities: list[str]) -> str:
    worst = "CLEAR"
    for severity in severities:
        if RISK_ORDER.index(severity) > RISK_ORDER.index(worst):
            worst = severity
    return worst


def _provenance_notice(state) -> DataProvenanceNotice:
    summary = state.kg_summary or {}
    sources: dict[str, str] = dict(summary.get("provenance") or {})
    blocked: dict[str, str] = dict(summary.get("blocked_sources") or {})
    synthetic = sorted(k for k, v in sources.items() if v == "SYNTHETIC_FIXTURE")
    warning = None
    if synthetic:
        warning = (
            "Some of this analysis rests on labelled synthetic fixtures, not real data: "
            + ", ".join(synthetic)
            + ". Findings that depend on them are marked SYNTHETIC_FIXTURE in their own "
            "citations and must not be read as real evidence."
        )
    return DataProvenanceNotice(
        sources=sources,
        synthetic_sources=synthetic,
        blocked_sources=blocked,
        warning=warning,
    )


def _findings_payload(
    request: AnalyzeRequest,
    regimen_name: str | None,
    regimen_drugs: list[str],
    flags,
    substitutes,
    alerts,
) -> dict[str, Any]:
    """The deterministic evidence the verifier is given, and nothing else."""
    return {
        "proposed_regimen": {
            "id": request.proposed_regimen_id,
            "name": regimen_name,
            "drugs": regimen_drugs,
        },
        "patient": json.loads(request.patient.model_dump_json()),
        "stockout_drugs": request.stockout_drugs,
        "patient_herbs": request.patient_herbs,
        "vector_1_clinical_flags": [json.loads(f.model_dump_json()) for f in flags],
        "vector_2_shortage_substitutes": [json.loads(s.model_dump_json()) for s in substitutes],
        "vector_3_herb_sabotage_alerts": [json.loads(a.model_dump_json()) for a in alerts],
    }


def analyze(request: AnalyzeRequest, state, run_llm: bool = True) -> RedTeamResponse:
    settings = get_settings()
    kg = state.kg
    if kg is None:
        raise RuntimeError("the knowledge graph is not loaded")

    regimen_node = kg.nodes.get(request.proposed_regimen_id, {})
    regimen_name = regimen_node.get("name")
    regimen_drugs = _regimen_drugs(kg, request.proposed_regimen_id)

    unresolved: list[str] = []
    if not regimen_drugs:
        unresolved.append(
            f"Regimen {request.proposed_regimen_id} is not in the catalogue, so its own "
            "drugs could not be checked"
        )

    # Vector 1 and Vector 3 on the proposed regimen.
    v1 = prosecutor.prosecute(request.patient, regimen_drugs, duck=state.duck)
    v3 = herb_guard.guard(kg, state.herb_index or {}, request.patient_herbs, regimen_drugs)

    # Vector 2, using the same two engines to judge each candidate.
    def assess(drugs: list[str]) -> tuple[int, bool]:
        flags = prosecutor.evaluate_rules(request.patient, drugs).flags
        herb_alerts = herb_guard.guard(
            kg, state.herb_index or {}, request.patient_herbs, drugs
        ).alerts
        severities = [f.severity for f in flags] + [a.severity for a in herb_alerts]
        return len(severities), "CRITICAL" in severities

    v2 = mutator.mutate(
        kg,
        request.patient,
        request.proposed_regimen_id,
        request.stockout_drugs,
        assess,
    )

    unresolved.extend(v1.unresolved)
    unresolved.extend(v2.unresolved)
    unresolved.extend(v3.unresolved)

    findings = _findings_payload(
        request, regimen_name, regimen_drugs, v1.flags, v2.substitutes, v3.alerts
    )
    if run_llm:
        verification = llm_verifier.verify(findings)
    else:
        from app.schemas.redteam import LLMVerification

        verification = LLMVerification(
            status="NOT_RUN",
            provider=settings.LLM_PROVIDER,
            detail="The verifier was skipped for this call.",
        )

    overall = _overall_risk([f.severity for f in v1.flags] + [a.severity for a in v3.alerts])

    return RedTeamResponse(
        overall_risk=overall,
        request_echo=request,
        proposed_regimen_name=regimen_name,
        proposed_regimen_drugs=regimen_drugs,
        prosecutor_flags=v1.flags,
        shortage_substitutes=v2.substitutes,
        herb_sabotage_alerts=v3.alerts,
        sabotage_subgraph=v3.subgraph,
        llm_verification=verification,
        data_provenance=_provenance_notice(state),
        unresolved_checks=unresolved,
    )
