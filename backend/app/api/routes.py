"""REST endpoints under /api/v1.

    POST /api/v1/redteam/analyze    all three vectors plus the LLM verifier
    GET  /api/v1/catalog/herbs      autocomplete over botanical and common names
    GET  /api/v1/catalog/regimens   conditions, regimens and component drugs

/health lives in app.main. Every response here is a declared Pydantic model, so
/openapi.json carries no untyped dict.
"""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, HTTPException, Query

from app.schemas.redteam import (
    AnalyzeRequest,
    ConditionCatalogEntry,
    HerbCatalogEntry,
    RedTeamResponse,
    RegimenCatalogEntry,
    RegimenCatalogResponse,
)
from app.state import STATE
from app.vectors import engine

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1")


def _require_graph():
    if STATE.kg is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "The knowledge graph is not loaded. Run python -m app.kg.ingest_all in "
                f"the backend directory. Load errors: {STATE.load_errors}"
            ),
        )
    return STATE.kg


def _provenance_sentence(values: set[str]) -> str:
    """Say plainly where this catalogue's rows come from."""
    if values == {"real_download"}:
        return "real_download"
    if values == {"SYNTHETIC_FIXTURE"}:
        return (
            "SYNTHETIC_FIXTURE - every row in this catalogue is a labelled fixture, "
            "not real data"
        )
    if not values:
        return "unknown"
    return (
        "mixed - each row carries its own provenance field; rows marked "
        "SYNTHETIC_FIXTURE are labelled fixtures, not real data"
    )


@router.post(
    "/redteam/analyze",
    response_model=RedTeamResponse,
    summary="Run all three adversarial vectors against a proposed regimen",
)
def analyze(request: AnalyzeRequest) -> RedTeamResponse:
    kg = _require_graph()
    if request.proposed_regimen_id not in kg:
        raise HTTPException(
            status_code=404,
            detail=(
                f"Regimen {request.proposed_regimen_id} is not in the catalogue. "
                "GET /api/v1/catalog/regimens lists the ids this build knows."
            ),
        )
    if request.patient.cancer_condition_id not in kg:
        raise HTTPException(
            status_code=404,
            detail=(
                f"Condition {request.patient.cancer_condition_id} is not in the "
                "catalogue. GET /api/v1/catalog/regimens lists the condition ids this "
                "build knows."
            ),
        )

    started = time.perf_counter()
    try:
        response = engine.analyze(request, STATE)
    except Exception as exc:  # the vectors are deterministic, so a failure is a bug
        log.exception("analyze failed")
        raise HTTPException(
            status_code=500, detail=f"{type(exc).__name__}: {exc}"
        ) from exc
    response.elapsed_ms = int((time.perf_counter() - started) * 1000)
    return response


@router.get(
    "/catalog/herbs",
    response_model=list[HerbCatalogEntry],
    summary="Autocomplete across botanical, English and Indian common herb names",
)
def catalog_herbs(
    q: str = Query(
        default="", description="Partial name; empty returns the whole catalogue"
    ),
    limit: int = Query(default=25, ge=1, le=200),
) -> list[HerbCatalogEntry]:
    kg = _require_graph()
    needle = q.strip().lower()

    ranked: list[tuple[int, str, HerbCatalogEntry]] = []
    for node, data in kg.nodes(data=True):
        if data.get("kind") != "IndianHerb":
            continue
        botanical = data.get("botanical_name") or node
        commons = list(data.get("common_names") or [])
        haystack = [botanical.lower(), *(c.lower() for c in commons)]

        if needle:
            if not any(needle in name for name in haystack):
                continue
            rank = 0 if any(name.startswith(needle) for name in haystack) else 1
        else:
            rank = 0

        compounds = sum(
            1
            for _, _, edge in kg.out_edges(node, data=True)
            if edge.get("rel") == "CONTAINS_COMPOUND"
        )
        ranked.append(
            (
                rank,
                botanical.lower(),
                HerbCatalogEntry(
                    herb_id=node,
                    botanical_name=botanical,
                    common_names=commons,
                    plant_part=data.get("plant_part"),
                    phytochemical_count=compounds,
                    provenance=data.get("provenance") or "unknown",
                ),
            )
        )

    ranked.sort(key=lambda row: (row[0], row[1]))
    return [entry for _, _, entry in ranked[:limit]]


@router.get(
    "/catalog/regimens",
    response_model=RegimenCatalogResponse,
    summary="Conditions, their regimens and each regimen's component drugs",
)
def catalog_regimens(
    condition: str | None = Query(
        default=None, description="A condition id; omit for every condition"
    ),
) -> RegimenCatalogResponse:
    kg = _require_graph()

    if condition is not None:
        node = kg.nodes.get(condition, {})
        if node.get("kind") != "CancerCondition":
            raise HTTPException(
                status_code=404,
                detail=f"Condition {condition} is not in the catalogue",
            )

    treated_by: dict[str, list[str]] = {}
    for source, target, data in kg.edges(data=True):
        if data.get("rel") == "TREATED_BY":
            treated_by.setdefault(source, []).append(target)

    conditions: list[ConditionCatalogEntry] = []
    regimens: list[RegimenCatalogEntry] = []
    drugs: set[str] = set()
    provenances: set[str] = set()

    for node, data in kg.nodes(data=True):
        if data.get("kind") != "CancerCondition":
            continue
        if condition is not None and node != condition:
            continue
        regimen_ids = treated_by.get(node, [])
        conditions.append(
            ConditionCatalogEntry(
                condition_id=node,
                name=data.get("name") or node,
                site=data.get("site"),
                regimen_count=len(regimen_ids),
            )
        )
        for regimen_id in sorted(regimen_ids):
            reg = kg.nodes[regimen_id]
            reg_drugs = sorted(
                kg.nodes[target].get("name") or target.split(":", 1)[-1]
                for _, target, edge in kg.out_edges(regimen_id, data=True)
                if edge.get("rel") == "CONTAINS"
            )
            drugs.update(reg_drugs)
            provenances.add(reg.get("provenance") or "unknown")
            regimens.append(
                RegimenCatalogEntry(
                    regimen_id=regimen_id,
                    name=reg.get("name") or regimen_id,
                    condition_id=node,
                    condition_name=data.get("name") or node,
                    treatment_line=reg.get("treatment_line") or "unknown",
                    intent=reg.get("intent") or "unknown",
                    drugs=reg_drugs,
                    evidence_studies=int(reg.get("studies") or 0),
                    provenance=reg.get("provenance") or "unknown",
                )
            )

    conditions.sort(key=lambda c: c.name)
    regimens.sort(key=lambda r: (r.condition_name, r.treatment_line, r.name))
    return RegimenCatalogResponse(
        conditions=conditions,
        regimens=regimens,
        drugs=sorted(drugs),
        provenance=_provenance_sentence(provenances),
    )
