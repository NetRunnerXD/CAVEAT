"""Health / readiness contract."""

from __future__ import annotations

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = Field(description="ok when the Knowledge Graph is loaded, else degraded")
    kg_nodes: int
    kg_edges: int
    node_kind_counts: dict[str, int] = Field(default_factory=dict)
    edge_rel_counts: dict[str, int] = Field(default_factory=dict)
    cyp450_models: dict[str, str] = Field(
        default_factory=dict, description="isoenzyme -> loaded model version"
    )
    llm_provider: str
    llm_model: str | None = None
    llm_configured: bool = Field(
        description="True when an API key / base URL is present for the selected provider"
    )
    data_provenance: dict[str, str] = Field(
        default_factory=dict,
        description="per-source note: 'real' download or labelled synthetic fixture",
    )
    load_errors: list[str] = Field(default_factory=list)
