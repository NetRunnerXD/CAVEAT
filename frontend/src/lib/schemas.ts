/**
 * Zod schemas mirroring the FastAPI Pydantic contracts field for field.
 *
 * Every response is parsed through these before anything is rendered, so a
 * malformed or uncited payload fails into an error banner rather than drawing
 * broken clinical advice. `provenance` is required wherever the backend sends
 * it, because the dashboard has to be able to label fixture data as fixture.
 */
import { z } from "zod";

export const SeveritySchema = z.enum(["CRITICAL", "HIGH", "MODERATE"]);
export const OverallRiskSchema = z.enum(["CRITICAL", "HIGH", "MODERATE", "CLEAR"]);
export const VectorTagSchema = z.enum(["V1_CLINICAL", "V2_SHORTAGE", "V3_HERB"]);
export const FailureModeSchema = z.enum([
  "TOXICITY_AMPLIFICATION",
  "EFFICACY_NEUTRALIZATION",
]);
export const ProvenanceSchema = z.enum(["real_download", "SYNTHETIC_FIXTURE", "spec"]);

export const EvidenceRefSchema = z.object({
  ref: z.string(),
  kind: z.enum([
    "openfda_label",
    "openfda_faers",
    "hemonc_concept",
    "imppat_phytochemical",
    "cyp450_model",
    "spec_assertion",
  ]),
  provenance: ProvenanceSchema,
  text: z.string().nullable().optional(),
});

export const ProsecutorFlagSchema = z.object({
  id: z.string(),
  vector: VectorTagSchema,
  severity: SeveritySchema,
  title: z.string(),
  mechanism: z.string(),
  recommended_action: z.string(),
  evidence_refs: z.array(z.string()).min(1),
  evidence: z.array(EvidenceRefSchema).default([]),
});

export const PenaltyBreakdownSchema = z.object({
  intent_gap: z.number(),
  evidence_gap: z.number(),
  toxicity_delta: z.number(),
  formula: z.string(),
});

export const ShortageSubstituteSchema = z.object({
  regimen_id: z.string(),
  regimen_name: z.string(),
  drugs: z.array(z.string()),
  penalty_score: z.number(),
  penalty_breakdown: PenaltyBreakdownSchema,
  evidence_studies: z.number(),
  evidence_studies_provenance: z.string(),
  treatment_line: z.string(),
  intent: z.string(),
  stock_safe: z.boolean(),
  new_warning_count: z.number(),
  evidence_refs: z.array(z.string()).min(1),
});

export const HerbSabotageAlertSchema = z.object({
  herb: z.string(),
  herb_common_names: z.array(z.string()).default([]),
  phytochemical: z.string(),
  phytochemical_id: z.string(),
  enzyme: z.string(),
  target_drug: z.string(),
  failure_mode: FailureModeSchema,
  inhibition_prob: z.number(),
  enzyme_weight: z.number(),
  path_risk_score: z.number(),
  severity: SeveritySchema,
  mechanism: z.string(),
  pause_guidance: z.string(),
  model_version: z.string(),
  evidence_refs: z.array(z.string()).min(1),
  evidence: z.array(EvidenceRefSchema).default([]),
});

export const GraphNodeSchema = z.object({
  id: z.string(),
  kind: z.string(),
  label: z.string(),
  column: z.number(),
  provenance: z.string().nullable().optional(),
});

export const GraphEdgeSchema = z.object({
  id: z.string(),
  source: z.string(),
  target: z.string(),
  rel: z.string(),
  label: z.string().nullable().optional(),
  failure_mode: FailureModeSchema.nullable().optional(),
  probability: z.number().nullable().optional(),
});

export const SabotageSubgraphSchema = z.object({
  nodes: z.array(GraphNodeSchema).default([]),
  edges: z.array(GraphEdgeSchema).default([]),
});

export const LLMVerificationSchema = z.object({
  status: z.enum(["CLEAR", "ISSUES_FOUND", "NOT_RUN", "ERROR"]),
  provider: z.string(),
  model: z.string().nullable().optional(),
  narrative: z.string().nullable().optional(),
  citation_check_passed: z.boolean().nullable().optional(),
  invented_source_ids: z.array(z.string()).default([]),
  detail: z.string().nullable().optional(),
});

export const DataProvenanceNoticeSchema = z.object({
  sources: z.record(z.string(), z.string()),
  synthetic_sources: z.array(z.string()).default([]),
  blocked_sources: z.record(z.string(), z.string()).default({}),
  warning: z.string().nullable().optional(),
});

export const PatientLabsSchema = z.object({
  crcl_ml_min: z.number().nullable().optional(),
  bilirubin_mg_dl: z.number().nullable().optional(),
  anc_k_ul: z.number().nullable().optional(),
});

export const PatientProfileSchema = z.object({
  age: z.number().int().min(0).max(120),
  sex: z.enum(["F", "M", "O"]),
  cancer_condition_id: z.string(),
  treatment_line: z.string(),
  labs: PatientLabsSchema,
  biomarkers_tested: z.array(z.string()),
  comorbidities: z.array(z.string()),
  concurrent_meds: z.array(z.string()),
});

export const AnalyzeRequestSchema = z.object({
  patient: PatientProfileSchema,
  proposed_regimen_id: z.string(),
  stockout_drugs: z.array(z.string()),
  patient_herbs: z.array(z.string()),
});

export const RedTeamResponseSchema = z.object({
  overall_risk: OverallRiskSchema,
  request_echo: AnalyzeRequestSchema,
  proposed_regimen_name: z.string().nullable().optional(),
  proposed_regimen_drugs: z.array(z.string()).default([]),
  prosecutor_flags: z.array(ProsecutorFlagSchema).default([]),
  shortage_substitutes: z.array(ShortageSubstituteSchema).default([]),
  herb_sabotage_alerts: z.array(HerbSabotageAlertSchema).default([]),
  sabotage_subgraph: SabotageSubgraphSchema,
  llm_verification: LLMVerificationSchema,
  data_provenance: DataProvenanceNoticeSchema,
  unresolved_checks: z.array(z.string()).default([]),
  disclaimer: z.string(),
  elapsed_ms: z.number(),
});

export const HerbCatalogEntrySchema = z.object({
  herb_id: z.string(),
  botanical_name: z.string(),
  common_names: z.array(z.string()).default([]),
  plant_part: z.string().nullable().optional(),
  phytochemical_count: z.number(),
  provenance: z.string(),
});

export const HerbCatalogSchema = z.array(HerbCatalogEntrySchema);

export const ConditionCatalogEntrySchema = z.object({
  condition_id: z.string(),
  name: z.string(),
  site: z.string().nullable().optional(),
  regimen_count: z.number(),
});

export const RegimenCatalogEntrySchema = z.object({
  regimen_id: z.string(),
  name: z.string(),
  condition_id: z.string(),
  condition_name: z.string(),
  treatment_line: z.string(),
  intent: z.string(),
  drugs: z.array(z.string()),
  evidence_studies: z.number(),
  provenance: z.string(),
});

export const RegimenCatalogResponseSchema = z.object({
  conditions: z.array(ConditionCatalogEntrySchema),
  regimens: z.array(RegimenCatalogEntrySchema),
  drugs: z.array(z.string()),
  provenance: z.string(),
});

export const HealthResponseSchema = z.object({
  status: z.string(),
  kg_nodes: z.number(),
  kg_edges: z.number(),
  node_kind_counts: z.record(z.string(), z.number()),
  edge_rel_counts: z.record(z.string(), z.number()),
  cyp450_models: z.record(z.string(), z.string()),
  llm_provider: z.string(),
  llm_model: z.string().nullable().optional(),
  llm_configured: z.boolean(),
  data_provenance: z.record(z.string(), z.string()),
  load_errors: z.array(z.string()).default([]),
});

export type Severity = z.infer<typeof SeveritySchema>;
export type OverallRisk = z.infer<typeof OverallRiskSchema>;
export type EvidenceRef = z.infer<typeof EvidenceRefSchema>;
export type ProsecutorFlag = z.infer<typeof ProsecutorFlagSchema>;
export type ShortageSubstitute = z.infer<typeof ShortageSubstituteSchema>;
export type HerbSabotageAlert = z.infer<typeof HerbSabotageAlertSchema>;
export type SabotageSubgraph = z.infer<typeof SabotageSubgraphSchema>;
export type DataProvenanceNotice = z.infer<typeof DataProvenanceNoticeSchema>;
export type LLMVerification = z.infer<typeof LLMVerificationSchema>;
export type AnalyzeRequest = z.infer<typeof AnalyzeRequestSchema>;
export type RedTeamResponse = z.infer<typeof RedTeamResponseSchema>;
export type HerbCatalogEntry = z.infer<typeof HerbCatalogEntrySchema>;
export type RegimenCatalogEntry = z.infer<typeof RegimenCatalogEntrySchema>;
export type ConditionCatalogEntry = z.infer<typeof ConditionCatalogEntrySchema>;
export type RegimenCatalogResponse = z.infer<typeof RegimenCatalogResponseSchema>;
export type HealthResponse = z.infer<typeof HealthResponseSchema>;
