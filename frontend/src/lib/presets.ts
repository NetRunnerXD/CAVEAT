/**
 * One-click demo trap cases.
 *
 * Each preset says which of the three vectors it actually trips and why, so a
 * reviewer is never left guessing whether an empty tab means "no risk" or "this
 * case does not reach that vector". The gallbladder case is the payload printed
 * in the build specification itself.
 */
import type { AnalyzeRequest } from "@/lib/schemas";

export type TrapPreset = {
  id: string;
  label: string;
  summary: string;
  /** The vectors this case is built to trip. */
  triggers: Array<"V1_CLINICAL" | "V2_SHORTAGE" | "V3_HERB">;
  /** Why a vector stays empty, where one does. */
  quietVectorNote?: string;
  request: AnalyzeRequest;
};

export const TRAP_PRESETS: TrapPreset[] = [
  {
    id: "oral-tpf",
    label: "Oral cavity SCC - TPF, cisplatin stockout",
    summary:
      "61-year-old on TPF with CrCl 48, ANC 1.1, no DPYD result, cisplatin out of stock, taking black pepper extract.",
    triggers: ["V1_CLINICAL", "V2_SHORTAGE", "V3_HERB"],
    request: {
      patient: {
        age: 61,
        sex: "M",
        cancer_condition_id: "cond:oral_scc",
        treatment_line: "1L",
        labs: { crcl_ml_min: 48, bilirubin_mg_dl: 0.8, anc_k_ul: 1.1 },
        biomarkers_tested: [],
        comorbidities: [],
        concurrent_meds: [],
      },
      proposed_regimen_id: "reg:tpf",
      stockout_drugs: ["cisplatin"],
      patient_herbs: ["Piper nigrum"],
    },
  },
  {
    id: "breast-tc",
    label: "Breast carcinoma - TC, docetaxel stockout",
    summary:
      "54-year-old on TC with ANC 1.3 and docetaxel out of stock, taking black pepper and chilli extracts.",
    triggers: ["V1_CLINICAL", "V2_SHORTAGE", "V3_HERB"],
    request: {
      patient: {
        age: 54,
        sex: "F",
        cancer_condition_id: "cond:breast_ca",
        treatment_line: "1L",
        labs: { crcl_ml_min: 88, bilirubin_mg_dl: 1.1, anc_k_ul: 1.3 },
        biomarkers_tested: ["HER2"],
        comorbidities: [],
        concurrent_meds: [],
      },
      proposed_regimen_id: "reg:tc_breast",
      stockout_drugs: ["docetaxel"],
      patient_herbs: ["Piper nigrum", "Capsicum annuum"],
    },
  },
  {
    id: "gallbladder-gemcis",
    label: "Gallbladder carcinoma - the specification's own case",
    summary:
      "58-year-old on gemcitabine and cisplatin with CrCl 42, chronic kidney disease, warfarin and a cisplatin stockout.",
    triggers: ["V1_CLINICAL", "V2_SHORTAGE"],
    quietVectorNote:
      "No herb alert fires here. Neither gemcitabine nor cisplatin has a CYP450 clearance pathway on its FDA label, so there is no route for a herb to reach them in this build.",
    request: {
      patient: {
        age: 58,
        sex: "F",
        cancer_condition_id: "cond:gallbladder_ca",
        treatment_line: "1L",
        labs: { crcl_ml_min: 42, bilirubin_mg_dl: 1.4, anc_k_ul: 2.1 },
        biomarkers_tested: ["HER2"],
        comorbidities: ["chronic_kidney_disease"],
        concurrent_meds: ["warfarin"],
      },
      proposed_regimen_id: "reg:gemcitabine_cisplatin",
      stockout_drugs: ["cisplatin"],
      patient_herbs: ["Curcuma longa", "Piper nigrum"],
    },
  },
  {
    id: "breast-tamoxifen",
    label: "Breast carcinoma - adjuvant tamoxifen, efficacy neutralised",
    summary:
      "49-year-old on adjuvant tamoxifen taking black pepper extract, which blocks the CYP2D6 step that activates it.",
    triggers: ["V2_SHORTAGE", "V3_HERB"],
    quietVectorNote:
      "No clinical flag fires here. None of the organ-function or interaction rules bound to a real FDA label in this build covers tamoxifen.",
    request: {
      patient: {
        age: 49,
        sex: "F",
        cancer_condition_id: "cond:breast_ca",
        treatment_line: "1L",
        labs: { crcl_ml_min: 95, bilirubin_mg_dl: 0.7, anc_k_ul: 4.2 },
        biomarkers_tested: ["HER2", "ER"],
        comorbidities: [],
        concurrent_meds: [],
      },
      proposed_regimen_id: "reg:tamoxifen_adj",
      stockout_drugs: ["tamoxifen"],
      patient_herbs: ["Piper nigrum"],
    },
  },
];

export const EMPTY_REQUEST: AnalyzeRequest = {
  patient: {
    age: 60,
    sex: "F",
    cancer_condition_id: "",
    treatment_line: "1L",
    labs: { crcl_ml_min: null, bilirubin_mg_dl: null, anc_k_ul: null },
    biomarkers_tested: [],
    comorbidities: [],
    concurrent_meds: [],
  },
  proposed_regimen_id: "",
  stockout_drugs: [],
  patient_herbs: [],
};

/** The comorbidity and biomarker keys the backend's bound rules actually read. */
export const COMORBIDITY_OPTIONS = [
  { value: "chronic_kidney_disease", label: "Chronic kidney disease" },
  { value: "hepatic_impairment", label: "Hepatic impairment" },
  { value: "cardiac_dysfunction", label: "Cardiac dysfunction" },
];

export const BIOMARKER_OPTIONS = [
  { value: "DPYD", label: "DPYD / DPD deficiency" },
  { value: "HBV", label: "Hepatitis B (HBsAg)" },
  { value: "HER2", label: "HER2" },
  { value: "ER", label: "ER" },
  { value: "UGT1A1", label: "UGT1A1" },
];

export const TREATMENT_LINES = ["1L", "2L", "3L", "maintenance"];
