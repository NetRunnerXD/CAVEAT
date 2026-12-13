"""Strict request/response contracts for /api/v1/redteam/analyze (Pydantic v2).

Mirrored field-for-field by frontend/src/lib/schemas.ts (Zod).
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["CRITICAL", "HIGH", "MODERATE"]
OverallRisk = Literal["CRITICAL", "HIGH", "MODERATE", "CLEAR"]
VectorTag = Literal["V1_CLINICAL", "V2_SHORTAGE", "V3_HERB"]
FailureMode = Literal["TOXICITY_AMPLIFICATION", "EFFICACY_NEUTRALIZATION"]


class PatientLabs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crcl_ml_min: float | None = Field(default=None, ge=0, description="Creatinine clearance, mL/min")
    bilirubin_mg_dl: float | None = Field(default=None, ge=0, description="Total bilirubin, mg/dL")
    anc_k_ul: float | None = Field(
        default=None, ge=0, description="Absolute neutrophil count, thousands per microlitre"
    )


class PatientProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    age: Annotated[int, Field(ge=0, le=120)]
    sex: Literal["F", "M", "O"]
    cancer_condition_id: str
    treatment_line: str
    labs: PatientLabs = Field(default_factory=PatientLabs)
    biomarkers_tested: list[str] = Field(default_factory=list)
    comorbidities: list[str] = Field(default_factory=list)
    concurrent_meds: list[str] = Field(default_factory=list)


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient: PatientProfile
    proposed_regimen_id: str
    stockout_drugs: list[str] = Field(default_factory=list)
    patient_herbs: list[str] = Field(default_factory=list)


class EvidenceRef(BaseModel):
    """A single citation. `provenance` says whether it came from a real download."""

    model_config = ConfigDict(extra="forbid")

    ref: str
    kind: Literal[
        "openfda_label",
        "openfda_faers",
        "hemonc_concept",
        "imppat_phytochemical",
        "cyp450_model",
        "spec_assertion",
    ]
    provenance: Literal["real_download", "SYNTHETIC_FIXTURE", "spec"]
    text: str | None = Field(default=None, description="Verbatim source text, where available")


class ProsecutorFlag(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    vector: VectorTag
    severity: Severity
    title: str
    mechanism: str
    recommended_action: str
    evidence_refs: Annotated[list[str], Field(min_length=1)]
    evidence: list[EvidenceRef] = Field(default_factory=list)


class PenaltyBreakdown(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent_gap: float
    evidence_gap: float
    toxicity_delta: float
    formula: str = "0.45*IntentGap + 0.35*EvidenceGap + 0.20*ToxicityDelta"


class ShortageSubstitute(BaseModel):
    model_config = ConfigDict(extra="forbid")

    regimen_id: str
    regimen_name: str
    drugs: list[str]
    penalty_score: float
    penalty_breakdown: PenaltyBreakdown
    evidence_studies: int
    evidence_studies_provenance: str
    treatment_line: str
    intent: str
    stock_safe: bool
    new_warning_count: int
    evidence_refs: Annotated[list[str], Field(min_length=1)]


class HerbSabotageAlert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    herb: str
    herb_common_names: list[str] = Field(default_factory=list)
    phytochemical: str
    phytochemical_id: str
    enzyme: str
    target_drug: str
    failure_mode: FailureMode
    inhibition_prob: float
    enzyme_weight: float
    path_risk_score: float
    severity: Severity
    mechanism: str
    pause_guidance: str
    model_version: str
    evidence_refs: Annotated[list[str], Field(min_length=1)]
    evidence: list[EvidenceRef] = Field(default_factory=list)


class GraphNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    kind: str
    label: str
    column: int = Field(description="0=herb, 1=phytochemical, 2=enzyme, 3=drug")
    provenance: str | None = None


class GraphEdge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    source: str
    target: str
    rel: str
    label: str | None = None
    failure_mode: FailureMode | None = None
    probability: float | None = None


class SabotageSubgraph(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)


class LLMVerification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["CLEAR", "ISSUES_FOUND", "NOT_RUN", "ERROR"]
    provider: str
    model: str | None = None
    narrative: str | None = None
    citation_check_passed: bool | None = Field(
        default=None,
        description="True when every source_id the LLM returned exists verbatim in the input",
    )
    invented_source_ids: list[str] = Field(default_factory=list)
    detail: str | None = None


class DataProvenanceNotice(BaseModel):
    """What in this response came from a real download and what did not."""

    model_config = ConfigDict(extra="forbid")

    sources: dict[str, str]
    synthetic_sources: list[str] = Field(default_factory=list)
    blocked_sources: dict[str, str] = Field(default_factory=dict)
    warning: str | None = None


class RedTeamResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    overall_risk: OverallRisk
    request_echo: AnalyzeRequest
    proposed_regimen_name: str | None = None
    proposed_regimen_drugs: list[str] = Field(default_factory=list)
    prosecutor_flags: list[ProsecutorFlag] = Field(default_factory=list)
    shortage_substitutes: list[ShortageSubstitute] = Field(default_factory=list)
    herb_sabotage_alerts: list[HerbSabotageAlert] = Field(default_factory=list)
    sabotage_subgraph: SabotageSubgraph = Field(default_factory=SabotageSubgraph)
    llm_verification: LLMVerification
    data_provenance: DataProvenanceNotice
    unresolved_checks: list[str] = Field(
        default_factory=list,
        description="Checks that could not run, e.g. a threshold no source supplies",
    )
    disclaimer: str = (
        "Decision-Support Research Prototype - Clinician Verification Required"
    )
    elapsed_ms: int = 0


# ------------------------------------------------------------------ catalog
class HerbCatalogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    herb_id: str
    botanical_name: str
    common_names: list[str] = Field(default_factory=list)
    plant_part: str | None = None
    phytochemical_count: int
    provenance: str


class RegimenCatalogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    regimen_id: str
    name: str
    condition_id: str
    condition_name: str
    treatment_line: str
    intent: str
    drugs: list[str]
    evidence_studies: int
    provenance: str


class ConditionCatalogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    condition_id: str
    name: str
    site: str | None = None
    regimen_count: int


class RegimenCatalogResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conditions: list[ConditionCatalogEntry]
    regimens: list[RegimenCatalogEntry]
    drugs: list[str]
    provenance: str
