"""FastAPI entry point: CORS, lifespan Knowledge Graph loader, /health."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.schemas.health import HealthResponse
from app.state import STATE

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    STATE.load()
    yield
    STATE.close()


app = FastAPI(
    title="3-Vector Oncology Regimen Red-Teamer",
    description=(
        "Adversarial oncology safety engine. Decision-support research prototype - "
        "clinician verification required."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse, tags=["meta"])
def health() -> HealthResponse:
    kg = STATE.kg
    return HealthResponse(
        status="ok" if kg is not None and kg.number_of_nodes() > 0 else "degraded",
        kg_nodes=kg.number_of_nodes() if kg is not None else 0,
        kg_edges=kg.number_of_edges() if kg is not None else 0,
        node_kind_counts=STATE.kg_summary.get("node_kinds", {}),
        edge_rel_counts=STATE.kg_summary.get("edge_rels", {}),
        cyp450_models={
            enz: m.get("model_version", "unknown")
            for enz, m in STATE.model_metrics.get("enzymes", {}).items()
        },
        llm_provider=settings.LLM_PROVIDER,
        llm_model=(
            settings.GEMINI_MODEL
            if settings.LLM_PROVIDER == "gemini"
            else settings.OLLAMA_MODEL
            if settings.LLM_PROVIDER == "ollama"
            else None
        ),
        llm_configured=_llm_configured(),
        data_provenance=STATE.kg_summary.get("provenance", {}),
        load_errors=STATE.load_errors,
    )


def _llm_configured() -> bool:
    if settings.LLM_PROVIDER == "gemini":
        return bool(settings.GEMINI_API_KEY)
    if settings.LLM_PROVIDER == "ollama":
        return bool(settings.OLLAMA_BASE_URL)
    return False


# Routers are registered after /health so the health probe never depends on them.
from app.api.routes import router as v1_router  # noqa: E402

app.include_router(v1_router)
