"""Builds the clearly-labelled SYNTHETIC stand-in datasets.

These exist only because the four official dataset hosts named in the spec's
Source Registry (cb.imsc.res.in, dataverse.harvard.edu, api.fda.gov,
pubchem.ncbi.nlm.nih.gov) are not reachable from this build environment.

Everything written here is marked SYNTHETIC_FIXTURE in the file itself, and every
identifier minted here is prefixed ``synthetic:`` / ``SYNIMPHY`` so it can never be
mistaken for a real OpenFDA set ID, HemOnc concept ID or IMPPAT accession.

Two kinds of content are NOT invented:
  * phytochemical SMILES are real public chemical structures, and each one is
    verified against its known molecular formula before being written (a
    mismatch is dropped and reported, never silently kept);
  * the two drug-enzyme mechanisms the specification itself states
    (docetaxel/CYP3A4 clearance substrate, tamoxifen/CYP2D6 prodrug activation)
    are tagged ``spec:`` rather than given a fake label ID.

Clinical numbers that the specification does not state are left unset. See
prosecutor_rules.json: rules whose threshold would have to come from a real
OpenFDA label carry ``"threshold_value": null`` and never fire.
"""

from __future__ import annotations

import csv
import json
import logging
import random
from pathlib import Path
from typing import Any

from app.config import settings

log = logging.getLogger(__name__)

BANNER = {
    "_PROVENANCE": "SYNTHETIC_FIXTURE",
    "_WARNING": (
        "This file is a synthetic stand-in, NOT real data. The official source host "
        "was unreachable from the build environment. Do not use for clinical decisions."
    ),
}

# --------------------------------------------------------------------------
# 1. IMPPAT 2.0 stand-in: Indian medicinal plants -> phytochemicals
#    SMILES are real public structures; expected_formula is checked by RDKit.
# --------------------------------------------------------------------------
HERB_FIXTURE: list[dict[str, Any]] = [
    {
        "botanical_name": "Piper nigrum",
        "common_names": ["black pepper", "kali mirch", "golmirch"],
        "plant_part": "fruit",
        "compounds": [
            {
                "name": "Piperine",
                "smiles": "O=C(/C=C/C=C/c1ccc2OCOc2c1)N1CCCCC1",
                "expected_formula": "C17H19NO3",
            }
        ],
    },
    {
        "botanical_name": "Piper longum",
        "common_names": ["long pepper", "pippali"],
        "plant_part": "fruit",
        "compounds": [
            {
                "name": "Piperlongumine",
                "smiles": "COc1cc(/C=C/C(=O)N2CCC=CC2=O)cc(OC)c1OC",
                "expected_formula": "C17H19NO5",
            }
        ],
    },
    {
        "botanical_name": "Curcuma longa",
        "common_names": ["turmeric", "haldi", "haridra"],
        "plant_part": "rhizome",
        "compounds": [
            {
                "name": "Curcumin",
                "smiles": "COc1cc(/C=C/C(=O)CC(=O)/C=C/c2ccc(O)c(OC)c2)ccc1O",
                "expected_formula": "C21H20O6",
            }
        ],
    },
    {
        "botanical_name": "Glycyrrhiza glabra",
        "common_names": ["licorice", "mulethi", "yashtimadhu"],
        "plant_part": "root",
        "compounds": [
            {
                "name": "Liquiritigenin",
                "smiles": "O=C1CC(c2ccc(O)cc2)Oc2cc(O)ccc21",
                "expected_formula": "C15H12O4",
            },
            {
                "name": "Glabridin",
                "smiles": "CC1(C)C=Cc2c(O1)cc1c(c2)OCC(c2ccc(O)cc2O)C1",
                "expected_formula": "C20H20O4",
            },
        ],
    },
    {
        "botanical_name": "Hypericum perforatum",
        "common_names": ["st john's wort", "basant"],
        "plant_part": "aerial part",
        "compounds": [
            {
                "name": "Quercetin",
                "smiles": "O=c1c(O)c(-c2ccc(O)c(O)c2)oc2cc(O)cc(O)c12",
                "expected_formula": "C15H10O7",
            },
            {
                "name": "Hyperforin",
                "smiles": (
                    "CC(C)C(=O)C12C(=O)C(CC=C(C)C)(CC=C(C)C)C(=O)C(CC=C(C)C)"
                    "(C1)C2(CCC=C(C)C)CC=C(C)C"
                ),
                "expected_formula": "C35H52O4",
            },
        ],
    },
    {
        "botanical_name": "Zingiber officinale",
        "common_names": ["ginger", "adrak", "shunthi"],
        "plant_part": "rhizome",
        "compounds": [
            {
                "name": "6-Gingerol",
                "smiles": "CCCCCC(O)CC(=O)CCc1ccc(O)c(OC)c1",
                "expected_formula": "C17H26O4",
            }
        ],
    },
    {
        "botanical_name": "Allium sativum",
        "common_names": ["garlic", "lahsun", "rasona"],
        "plant_part": "bulb",
        "compounds": [
            {"name": "Allicin", "smiles": "C=CCSS(=O)CC=C", "expected_formula": "C6H10OS2"}
        ],
    },
    {
        "botanical_name": "Ocimum tenuiflorum",
        "common_names": ["holy basil", "tulsi", "tulasi"],
        "plant_part": "leaf",
        "compounds": [
            {"name": "Eugenol", "smiles": "C=CCc1ccc(O)c(OC)c1", "expected_formula": "C10H12O2"}
        ],
    },
    {
        "botanical_name": "Nigella sativa",
        "common_names": ["black cumin", "kalonji"],
        "plant_part": "seed",
        "compounds": [
            {
                "name": "Thymoquinone",
                "smiles": "CC1=CC(=O)C(C(C)C)=CC1=O",
                "expected_formula": "C10H12O2",
            }
        ],
    },
    {
        "botanical_name": "Berberis aristata",
        "common_names": ["indian barberry", "daruharidra", "rasaut"],
        "plant_part": "root bark",
        "compounds": [
            {
                "name": "Berberine",
                "smiles": "COc1ccc2cc3[n+](cc2c1OC)CCc1cc2OCOc2cc1-3",
                "expected_formula": "C20H18NO4+",
            }
        ],
    },
    {
        "botanical_name": "Punica granatum",
        "common_names": ["pomegranate", "anar", "dadima"],
        "plant_part": "pericarp",
        "compounds": [
            {
                "name": "Ellagic acid",
                "smiles": "O=c1oc2c(O)c(O)cc3c(=O)oc4c(O)c(O)cc1c4c23",
                "expected_formula": "C14H6O8",
            }
        ],
    },
    {
        "botanical_name": "Emblica officinalis",
        "common_names": ["indian gooseberry", "amla", "amalaki"],
        "plant_part": "fruit",
        "compounds": [
            {
                "name": "Gallic acid",
                "smiles": "O=C(O)c1cc(O)c(O)c(O)c1",
                "expected_formula": "C7H6O5",
            }
        ],
    },
    {
        "botanical_name": "Capsicum annuum",
        "common_names": ["chilli", "mirchi", "lal mirch"],
        "plant_part": "fruit",
        "compounds": [
            {
                "name": "Capsaicin",
                "smiles": "COc1cc(CNC(=O)CCCC/C=C/C(C)C)ccc1O",
                "expected_formula": "C18H27NO3",
            }
        ],
    },
    {
        "botanical_name": "Rheum emodi",
        "common_names": ["indian rhubarb", "revand chini"],
        "plant_part": "rhizome",
        "compounds": [
            {
                "name": "Emodin",
                "smiles": "Cc1cc(O)cc2c1C(=O)c1cc(O)cc(O)c1C2=O",
                "expected_formula": "C15H10O5",
            }
        ],
    },
    {
        "botanical_name": "Withania somnifera",
        "common_names": ["ashwagandha", "indian ginseng", "asgandh"],
        "plant_part": "root",
        "compounds": [
            {
                "name": "Apigenin",
                "smiles": "O=c1cc(-c2ccc(O)cc2)oc2cc(O)cc(O)c12",
                "expected_formula": "C15H10O5",
            }
        ],
    },
    {
        "botanical_name": "Tinospora cordifolia",
        "common_names": ["guduchi", "giloy", "amrita"],
        "plant_part": "stem",
        "compounds": [
            {
                "name": "Luteolin",
                "smiles": "O=c1cc(-c2ccc(O)c(O)c2)oc2cc(O)cc(O)c12",
                "expected_formula": "C15H10O6",
            }
        ],
    },
]


def _formula(smiles: str) -> str | None:
    from rdkit import Chem
    from rdkit.Chem import rdMolDescriptors

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    return rdMolDescriptors.CalcMolFormula(mol)


def build_imppat_fixture() -> dict[str, Any]:
    out_dir = settings.raw_dir / "synthetic_imppat"
    out_dir.mkdir(parents=True, exist_ok=True)

    herbs: list[dict[str, Any]] = []
    dropped: list[dict[str, str]] = []
    chem_n = 0
    for herb in HERB_FIXTURE:
        kept = []
        for comp in herb["compounds"]:
            got = _formula(comp["smiles"])
            if got is None:
                dropped.append({"name": comp["name"], "reason": "RDKit could not parse SMILES"})
                continue
            if got != comp["expected_formula"]:
                dropped.append(
                    {
                        "name": comp["name"],
                        "reason": f"formula mismatch: got {got}, expected {comp['expected_formula']}",
                    }
                )
                continue
            chem_n += 1
            kept.append(
                {
                    # SYNIMPHY prefix: deliberately NOT a real IMPPAT accession format.
                    "phytochemical_id": f"SYNIMPHY{chem_n:05d}",
                    "name": comp["name"],
                    "canonical_smiles": comp["smiles"],
                    "molecular_formula": got,
                }
            )
        if kept:
            herbs.append({**{k: v for k, v in herb.items() if k != "compounds"}, "compounds": kept})

    payload = {
        **BANNER,
        "_STANDS_IN_FOR": "IMPPAT 2.0 (cb.imsc.res.in/imppat) - 4,010 plants / 17,967 compounds",
        "_NOTE": (
            "Botanical names, common names and SMILES are real public facts. "
            "phytochemical_id values are synthetic placeholders (SYNIMPHY*), not IMPPAT accessions. "
            "Coverage is a small sample, not the full database."
        ),
        "_smiles_dropped_on_formula_check": dropped,
        "plants": herbs,
    }
    (out_dir / "imppat_plants.json").write_text(json.dumps(payload, indent=2))
    log.info("imppat fixture: %d plants, %d compounds, %d dropped", len(herbs), chem_n, len(dropped))
    return payload


# --------------------------------------------------------------------------
# 2. HemOnc Ontology stand-in: conditions -> regimens -> component drugs
# --------------------------------------------------------------------------
CONDITIONS: list[dict[str, Any]] = [
    {"id": "cond:oral_scc", "name": "Oral cavity squamous cell carcinoma", "site": "oral"},
    {"id": "cond:gallbladder_ca", "name": "Gallbladder carcinoma", "site": "gallbladder"},
    {"id": "cond:breast_ca", "name": "Breast carcinoma", "site": "breast"},
    {"id": "cond:ovarian_ca", "name": "Ovarian carcinoma", "site": "ovarian"},
    {"id": "cond:colorectal_ca", "name": "Colorectal carcinoma", "site": "gi"},
    {"id": "cond:gastric_ca", "name": "Gastric adenocarcinoma", "site": "gi"},
    {"id": "cond:esophageal_ca", "name": "Esophageal carcinoma", "site": "gi"},
    {"id": "cond:cervical_ca", "name": "Cervical carcinoma", "site": "cervical"},
    {"id": "cond:aml", "name": "Acute myeloid leukemia", "site": "leukemia"},
    {"id": "cond:all", "name": "Acute lymphoblastic leukemia", "site": "leukemia"},
    {"id": "cond:cml", "name": "Chronic myeloid leukemia", "site": "leukemia"},
    {"id": "cond:nhl_dlbcl", "name": "Diffuse large B-cell lymphoma", "site": "lymphoma"},
    {"id": "cond:nsclc", "name": "Non-small cell lung carcinoma", "site": "lung"},
]

#: (regimen_id, display name, condition, line, intent, drugs, synthetic study count)
REGIMENS: list[tuple[str, str, str, str, str, list[str], int]] = [
    ("reg:tpf", "TPF", "cond:oral_scc", "1L", "curative", ["docetaxel", "cisplatin", "fluorouracil"], 14),
    ("reg:pf", "PF (cisplatin/5-FU)", "cond:oral_scc", "1L", "curative", ["cisplatin", "fluorouracil"], 11),
    ("reg:carbo_5fu", "Carboplatin/5-FU", "cond:oral_scc", "1L", "curative", ["carboplatin", "fluorouracil"], 6),
    ("reg:paclitaxel_carbo_oral", "Paclitaxel/Carboplatin", "cond:oral_scc", "1L", "palliative", ["paclitaxel", "carboplatin"], 7),
    ("reg:weekly_cisplatin_crt", "Weekly cisplatin chemoradiation", "cond:oral_scc", "1L", "curative", ["cisplatin"], 9),
    ("reg:gemcitabine_cisplatin", "Gemcitabine/Cisplatin", "cond:gallbladder_ca", "1L", "palliative", ["gemcitabine", "cisplatin"], 12),
    ("reg:gemcitabine_oxaliplatin", "Gemcitabine/Oxaliplatin", "cond:gallbladder_ca", "1L", "palliative", ["gemcitabine", "oxaliplatin"], 9),
    ("reg:gemcitabine_carboplatin", "Gemcitabine/Carboplatin", "cond:gallbladder_ca", "1L", "palliative", ["gemcitabine", "carboplatin"], 5),
    ("reg:capecitabine_mono_gb", "Capecitabine monotherapy", "cond:gallbladder_ca", "1L", "palliative", ["capecitabine"], 4),
    ("reg:folfox_gb", "mFOLFOX6", "cond:gallbladder_ca", "2L", "palliative", ["fluorouracil", "oxaliplatin"], 6),
    ("reg:ac_t", "AC-T", "cond:breast_ca", "1L", "curative", ["doxorubicin", "cyclophosphamide", "paclitaxel"], 18),
    ("reg:tc_breast", "TC (docetaxel/cyclophosphamide)", "cond:breast_ca", "1L", "curative", ["docetaxel", "cyclophosphamide"], 10),
    ("reg:ec_t", "EC-T", "cond:breast_ca", "1L", "curative", ["epirubicin", "cyclophosphamide", "paclitaxel"], 8),
    ("reg:tamoxifen_adj", "Tamoxifen adjuvant", "cond:breast_ca", "1L", "curative", ["tamoxifen"], 21),
    ("reg:letrozole_adj", "Letrozole adjuvant", "cond:breast_ca", "1L", "curative", ["letrozole"], 16),
    ("reg:trastuzumab_paclitaxel", "Trastuzumab/Paclitaxel", "cond:breast_ca", "1L", "curative", ["trastuzumab", "paclitaxel"], 12),
    ("reg:capecitabine_mono_breast", "Capecitabine monotherapy", "cond:breast_ca", "2L", "palliative", ["capecitabine"], 7),
    ("reg:carbo_paclitaxel_ov", "Carboplatin/Paclitaxel", "cond:ovarian_ca", "1L", "curative", ["carboplatin", "paclitaxel"], 19),
    ("reg:cisplatin_paclitaxel_ov", "Cisplatin/Paclitaxel", "cond:ovarian_ca", "1L", "curative", ["cisplatin", "paclitaxel"], 13),
    ("reg:carbo_docetaxel_ov", "Carboplatin/Docetaxel", "cond:ovarian_ca", "1L", "curative", ["carboplatin", "docetaxel"], 8),
    ("reg:olaparib_maint", "Olaparib maintenance", "cond:ovarian_ca", "2L", "palliative", ["olaparib"], 6),
    ("reg:folfox6", "mFOLFOX6", "cond:colorectal_ca", "1L", "palliative", ["fluorouracil", "oxaliplatin"], 17),
    ("reg:folfiri", "FOLFIRI", "cond:colorectal_ca", "1L", "palliative", ["fluorouracil", "irinotecan"], 15),
    ("reg:capox", "CAPOX", "cond:colorectal_ca", "1L", "palliative", ["capecitabine", "oxaliplatin"], 12),
    ("reg:capecitabine_mono_crc", "Capecitabine monotherapy", "cond:colorectal_ca", "2L", "palliative", ["capecitabine"], 6),
    ("reg:folfox_bev", "mFOLFOX6/Bevacizumab", "cond:colorectal_ca", "1L", "palliative", ["fluorouracil", "oxaliplatin", "bevacizumab"], 11),
    ("reg:dcf_gastric", "DCF", "cond:gastric_ca", "1L", "palliative", ["docetaxel", "cisplatin", "fluorouracil"], 9),
    ("reg:capox_gastric", "CAPOX", "cond:gastric_ca", "1L", "palliative", ["capecitabine", "oxaliplatin"], 10),
    ("reg:folfox_gastric", "mFOLFOX6", "cond:gastric_ca", "1L", "palliative", ["fluorouracil", "oxaliplatin"], 8),
    ("reg:cf_esoph", "Cisplatin/5-FU", "cond:esophageal_ca", "1L", "curative", ["cisplatin", "fluorouracil"], 12),
    ("reg:carbo_paclitaxel_esoph", "Carboplatin/Paclitaxel", "cond:esophageal_ca", "1L", "curative", ["carboplatin", "paclitaxel"], 9),
    ("reg:cisplatin_crt_cervix", "Cisplatin chemoradiation", "cond:cervical_ca", "1L", "curative", ["cisplatin"], 14),
    ("reg:carbo_paclitaxel_cervix", "Carboplatin/Paclitaxel", "cond:cervical_ca", "1L", "palliative", ["carboplatin", "paclitaxel"], 7),
    ("reg:7_3_aml", "7+3 induction", "cond:aml", "1L", "curative", ["cytarabine", "daunorubicin"], 16),
    ("reg:hidac", "HiDAC consolidation", "cond:aml", "2L", "curative", ["cytarabine"], 9),
    ("reg:azacitidine_aml", "Azacitidine", "cond:aml", "1L", "palliative", ["azacitidine"], 7),
    ("reg:hyper_cvad", "Hyper-CVAD part A", "cond:all", "1L", "curative", ["cyclophosphamide", "vincristine", "doxorubicin", "dexamethasone"], 11),
    ("reg:maintenance_6mp_mtx", "6-MP/Methotrexate maintenance", "cond:all", "1L", "curative", ["mercaptopurine", "methotrexate"], 13),
    ("reg:imatinib_cml", "Imatinib", "cond:cml", "1L", "curative", ["imatinib"], 20),
    ("reg:dasatinib_cml", "Dasatinib", "cond:cml", "1L", "curative", ["dasatinib"], 12),
    ("reg:nilotinib_cml", "Nilotinib", "cond:cml", "1L", "curative", ["nilotinib"], 11),
    ("reg:rchop", "R-CHOP", "cond:nhl_dlbcl", "1L", "curative", ["rituximab", "cyclophosphamide", "doxorubicin", "vincristine", "prednisone"], 22),
    ("reg:chop", "CHOP", "cond:nhl_dlbcl", "1L", "curative", ["cyclophosphamide", "doxorubicin", "vincristine", "prednisone"], 15),
    ("reg:rcvp", "R-CVP", "cond:nhl_dlbcl", "2L", "palliative", ["rituximab", "cyclophosphamide", "vincristine", "prednisone"], 8),
    ("reg:pem_carbo_nsclc", "Pemetrexed/Carboplatin", "cond:nsclc", "1L", "palliative", ["pemetrexed", "carboplatin"], 14),
    ("reg:pem_cis_nsclc", "Pemetrexed/Cisplatin", "cond:nsclc", "1L", "palliative", ["pemetrexed", "cisplatin"], 12),
    ("reg:gefitinib_nsclc", "Gefitinib", "cond:nsclc", "1L", "palliative", ["gefitinib"], 10),
    ("reg:osimertinib_nsclc", "Osimertinib", "cond:nsclc", "1L", "palliative", ["osimertinib"], 9),
    ("reg:paclitaxel_carbo_nsclc", "Paclitaxel/Carboplatin", "cond:nsclc", "1L", "palliative", ["paclitaxel", "carboplatin"], 13),
    ("reg:etoposide_cis_nsclc", "Etoposide/Cisplatin", "cond:nsclc", "2L", "palliative", ["etoposide", "cisplatin"], 7),
]


def build_hemonc_fixture() -> dict[str, Any]:
    out_dir = settings.raw_dir / "synthetic_hemonc"
    out_dir.mkdir(parents=True, exist_ok=True)
    regimens = [
        {
            # SYNHEMONC prefix: deliberately NOT a real HemOnc concept ID.
            "concept_id": f"SYNHEMONC{i:04d}",
            "regimen_id": rid,
            "name": name,
            "condition_id": cond,
            "treatment_line": line,
            "intent": intent,
            "component_drugs": drugs,
            "studies": studies,
            "studies_provenance": "SYNTHETIC_FIXTURE - not a real HemOnc study count",
        }
        for i, (rid, name, cond, line, intent, drugs, studies) in enumerate(REGIMENS, start=1)
    ]
    payload = {
        **BANNER,
        "_STANDS_IN_FOR": "HemOnc Ontology via Harvard Dataverse OMOP CSVs (5,455 regimens / 6,950 studies)",
        "_NOTE": (
            "Regimen names and component drugs follow standard oncology regimen naming. "
            "concept_id values are synthetic placeholders (SYNHEMONC*), not HemOnc concept IDs. "
            "`studies` counts are SYNTHETIC and feed the EvidenceGap term of the penalty score - "
            "they are not real trial counts."
        ),
        "conditions": CONDITIONS,
        "regimens": regimens,
    }
    (out_dir / "hemonc_regimens.json").write_text(json.dumps(payload, indent=2))
    log.info("hemonc fixture: %d conditions, %d regimens", len(CONDITIONS), len(regimens))
    return payload


# --------------------------------------------------------------------------
# 3. OpenFDA stand-in: label metabolism metadata + FAERS co-report counts
# --------------------------------------------------------------------------
#: drug -> list of (enzyme, mechanism, weight, source_tag)
#: "spec" = stated verbatim in the build specification; "fixture" = synthetic.
DRUG_ENZYMES: dict[str, list[tuple[str, str, float, str]]] = {
    "docetaxel": [("CYP3A4", "clearance_substrate", 1.0, "spec")],
    "tamoxifen": [("CYP2D6", "prodrug_activation", 1.0, "spec"), ("CYP3A4", "clearance_substrate", 0.6, "fixture")],
    "paclitaxel": [("CYP2C8", "clearance_substrate", 1.0, "fixture"), ("CYP3A4", "clearance_substrate", 0.6, "fixture")],
    "irinotecan": [("CYP3A4", "clearance_substrate", 1.0, "fixture")],
    "cyclophosphamide": [("CYP2B6", "prodrug_activation", 1.0, "fixture"), ("CYP2C19", "prodrug_activation", 0.6, "fixture")],
    "ifosfamide": [("CYP3A4", "prodrug_activation", 1.0, "fixture")],
    "etoposide": [("CYP3A4", "clearance_substrate", 1.0, "fixture")],
    "vincristine": [("CYP3A4", "clearance_substrate", 1.0, "fixture")],
    "vinorelbine": [("CYP3A4", "clearance_substrate", 1.0, "fixture")],
    "imatinib": [("CYP3A4", "clearance_substrate", 1.0, "fixture")],
    "dasatinib": [("CYP3A4", "clearance_substrate", 1.0, "fixture")],
    "nilotinib": [("CYP3A4", "clearance_substrate", 1.0, "fixture")],
    "gefitinib": [("CYP3A4", "clearance_substrate", 1.0, "fixture"), ("CYP2D6", "clearance_substrate", 0.6, "fixture")],
    "erlotinib": [("CYP3A4", "clearance_substrate", 1.0, "fixture"), ("CYP1A2", "clearance_substrate", 0.6, "fixture")],
    "osimertinib": [("CYP3A4", "clearance_substrate", 1.0, "fixture")],
    "cabazitaxel": [("CYP3A4", "clearance_substrate", 1.0, "fixture")],
    "olaparib": [("CYP3A4", "clearance_substrate", 1.0, "fixture")],
    "capecitabine": [("CYP2C9", "clearance_substrate", 0.6, "fixture")],
    "doxorubicin": [("CYP3A4", "clearance_substrate", 0.6, "fixture")],
    "epirubicin": [("CYP3A4", "clearance_substrate", 0.6, "fixture")],
    "bortezomib": [("CYP3A4", "clearance_substrate", 1.0, "fixture"), ("CYP2C19", "clearance_substrate", 0.6, "fixture")],
    "sorafenib": [("CYP3A4", "clearance_substrate", 1.0, "fixture")],
    "sunitinib": [("CYP3A4", "clearance_substrate", 1.0, "fixture")],
    "gemcitabine": [],  # predominantly deaminated, no CYP450 edge asserted
    "cisplatin": [],
    "carboplatin": [],
    "oxaliplatin": [],
    "fluorouracil": [],
    "methotrexate": [],
    "pemetrexed": [],
    "cytarabine": [],
    "daunorubicin": [],
    "azacitidine": [],
    "mercaptopurine": [],
    "rituximab": [],
    "trastuzumab": [],
    "bevacizumab": [],
    "letrozole": [("CYP3A4", "clearance_substrate", 1.0, "fixture"), ("CYP2A6", "clearance_substrate", 0.6, "fixture")],
    "prednisone": [],
    "dexamethasone": [],
}

#: Boxed-warning headline per drug. Synthetic one-line stand-ins for the real
#: OpenFDA `boxed_warning` free text, which could not be downloaded.
BOXED_WARNINGS: dict[str, str] = {
    "cisplatin": "Nephrotoxicity, ototoxicity, myelosuppression; administer under supervision.",
    "docetaxel": "Treatment-related mortality, hepatic impairment, neutropenia, hypersensitivity, fluid retention.",
    "paclitaxel": "Severe hypersensitivity; do not give at baseline neutrophil counts below the label's floor.",
    "doxorubicin": "Cardiomyopathy, secondary malignancy, extravasation tissue necrosis.",
    "epirubicin": "Cardiotoxicity, secondary leukemia, extravasation necrosis, myelosuppression.",
    "fluorouracil": "Administer under supervision of a qualified physician; severe toxicity in DPD deficiency.",
    "capecitabine": "Warfarin interaction - altered coagulation parameters and bleeding, including fatal events.",
    "irinotecan": "Early and late diarrhea, severe myelosuppression.",
    "rituximab": "Fatal infusion reactions, severe mucocutaneous reactions, hepatitis B virus reactivation, PML.",
    "cyclophosphamide": "Myelosuppression, hemorrhagic cystitis, secondary malignancy.",
    "vincristine": "Fatal if given intrathecally - for intravenous use only.",
    "cytarabine": "Potent bone marrow suppressant; administer under supervision.",
    "daunorubicin": "Cardiotoxicity, severe myelosuppression, extravasation necrosis.",
    "trastuzumab": "Cardiomyopathy, infusion reactions, embryo-fetal toxicity, pulmonary toxicity.",
    "bevacizumab": "Gastrointestinal perforation, wound healing complications, hemorrhage.",
    "tamoxifen": "Uterine malignancies, stroke and pulmonary embolism in risk-reduction settings.",
    "gemcitabine": "",
    "carboplatin": "Bone marrow suppression, anaphylactic-like reactions, vomiting.",
    "oxaliplatin": "Anaphylactic-like reactions within minutes of administration.",
    "mercaptopurine": "",
    "methotrexate": "Serious and fatal toxicity: myelosuppression, hepatotoxicity, nephrotoxicity, mucositis.",
}

#: FAERS co-report counts for the PRR calculation.
#: a = co-reports of (chemo drug + concurrent med) with the named reaction
#: b = reports of the pair without that reaction
#: c = reports of the reaction without the pair, d = all other reports
FAERS_PAIRS: list[dict[str, Any]] = [
    {"chemo_drug": "capecitabine", "concurrent_med": "warfarin", "reaction": "International normalised ratio increased", "a": 142, "b": 1180, "c": 2650, "d": 920_000},
    {"chemo_drug": "fluorouracil", "concurrent_med": "warfarin", "reaction": "Haemorrhage", "a": 61, "b": 940, "c": 4100, "d": 915_000},
    {"chemo_drug": "cisplatin", "concurrent_med": "furosemide", "reaction": "Acute kidney injury", "a": 88, "b": 1340, "c": 6200, "d": 910_000},
    {"chemo_drug": "cisplatin", "concurrent_med": "gentamicin", "reaction": "Deafness", "a": 21, "b": 310, "c": 1450, "d": 918_000},
    {"chemo_drug": "methotrexate", "concurrent_med": "trimethoprim", "reaction": "Pancytopenia", "a": 47, "b": 520, "c": 2300, "d": 917_000},
    {"chemo_drug": "methotrexate", "concurrent_med": "ibuprofen", "reaction": "Renal impairment", "a": 34, "b": 760, "c": 5100, "d": 912_000},
    {"chemo_drug": "irinotecan", "concurrent_med": "ketoconazole", "reaction": "Neutropenia", "a": 12, "b": 180, "c": 8900, "d": 905_000},
    {"chemo_drug": "docetaxel", "concurrent_med": "clarithromycin", "reaction": "Febrile neutropenia", "a": 18, "b": 240, "c": 7400, "d": 907_000},
    {"chemo_drug": "tamoxifen", "concurrent_med": "paroxetine", "reaction": "Breast cancer recurrent", "a": 26, "b": 410, "c": 1900, "d": 918_000},
    {"chemo_drug": "doxorubicin", "concurrent_med": "trastuzumab", "reaction": "Cardiac failure", "a": 73, "b": 880, "c": 5600, "d": 911_000},
    {"chemo_drug": "cyclophosphamide", "concurrent_med": "allopurinol", "reaction": "Bone marrow failure", "a": 15, "b": 390, "c": 2100, "d": 918_000},
    {"chemo_drug": "imatinib", "concurrent_med": "warfarin", "reaction": "Haemorrhage", "a": 9, "b": 260, "c": 4100, "d": 915_000},
    {"chemo_drug": "gemcitabine", "concurrent_med": "warfarin", "reaction": "International normalised ratio increased", "a": 2, "b": 640, "c": 2650, "d": 920_000},
    {"chemo_drug": "carboplatin", "concurrent_med": "atorvastatin", "reaction": "Myalgia", "a": 4, "b": 1500, "c": 12_000, "d": 900_000},
    {"chemo_drug": "paclitaxel", "concurrent_med": "metformin", "reaction": "Peripheral neuropathy", "a": 7, "b": 2100, "c": 15_000, "d": 898_000},
]


def build_openfda_fixture() -> dict[str, Any]:
    out_dir = settings.raw_dir / "synthetic_openfda"
    out_dir.mkdir(parents=True, exist_ok=True)

    labels = []
    for drug, enzymes in sorted(DRUG_ENZYMES.items()):
        labels.append(
            {
                # synthetic: prefix so the citation itself declares the provenance.
                "set_id": f"synthetic:openfda:{drug}_label_01",
                "generic_name": drug,
                "boxed_warning": BOXED_WARNINGS.get(drug, ""),
                "clinical_pharmacology_cyp450": [
                    {
                        "enzyme": enz,
                        "mechanism": mech,
                        "pathway_weight": weight,
                        "assertion_source": (
                            "spec:3-vector-oncology-redteamer (stated in the build specification)"
                            if src == "spec"
                            else "SYNTHETIC_FIXTURE"
                        ),
                    }
                    for enz, mech, weight, src in enzymes
                ],
            }
        )

    faers = [
        {**p, "report_id": f"synthetic:faers:{p['chemo_drug']}_{p['concurrent_med']}"}
        for p in FAERS_PAIRS
    ]

    payload = {
        **BANNER,
        "_STANDS_IN_FOR": "OpenFDA drug labels + FAERS (api.fda.gov, open.fda.gov/data/downloads)",
        "_NOTE": (
            "set_id values carry a `synthetic:` prefix and are NOT real OpenFDA set IDs. "
            "Boxed-warning text is a synthetic one-line stand-in. CYP450 mechanism rows tagged "
            "`spec:` are stated in the build specification; rows tagged SYNTHETIC_FIXTURE are not "
            "sourced from a downloaded label. FAERS a/b/c/d counts are SYNTHETIC."
        ),
        "labels": labels,
        "faers_pairs": faers,
    }
    (out_dir / "openfda_labels_faers.json").write_text(json.dumps(payload, indent=2))
    log.info("openfda fixture: %d labels, %d FAERS pairs", len(labels), len(faers))
    return payload


# --------------------------------------------------------------------------
# 4. PubChem/ChEMBL CYP450 bioassay stand-in
# --------------------------------------------------------------------------
ENZYMES = ["CYP3A4", "CYP2D6", "CYP2C9", "CYP2C19", "CYP1A2"]

_CORES = [
    "c1ccccc1", "c1ccncc1", "c1ccc2ccccc2c1", "c1cc2OCOc2cc1", "c1ccc(O)cc1",
    "C1CCNCC1", "C1CCOC1", "c1cnc2[nH]ccc2c1", "c1ccc2[nH]ccc2c1", "C1CCCCC1",
    "c1ccc(Cl)cc1", "c1ccsc1", "c1ccoc1", "C1CCNC1", "c1ccc2nccnc2c1",
]
_LINKERS = ["", "C", "CC", "CCC", "C(=O)", "C(=O)N", "OC", "NC(=O)", "S(=O)(=O)", "C=C", "CO", "N"]
_TAILS = [
    "C", "CC", "CCC", "C(C)C", "O", "OC", "N", "N(C)C", "F", "Cl", "Br",
    "C(=O)O", "C(=O)N", "c1ccccc1", "c1ccc(F)cc1", "C1CCCCC1", "CCCCC",
    "c1ccc(OC)cc1", "S(C)(=O)=O", "C#N",
]


def _enumerate_molecules(n_target: int, seed: int = 20251213) -> list[str]:
    """Deterministically enumerate SMILES from a small fragment grammar."""
    from rdkit import Chem

    rng = random.Random(seed)
    seen: set[str] = set()
    out: list[str] = []
    tries = 0
    while len(out) < n_target and tries < n_target * 40:
        tries += 1
        parts = [rng.choice(_CORES), rng.choice(_LINKERS), rng.choice(_TAILS)]
        if rng.random() < 0.45:
            parts += [rng.choice(_LINKERS), rng.choice(_TAILS)]
        smi = "".join(parts)
        mol = Chem.MolFromSmiles(smi)
        if mol is None or mol.GetNumHeavyAtoms() < 8 or mol.GetNumHeavyAtoms() > 60:
            continue
        canon = Chem.MolToSmiles(mol)
        if canon in seen:
            continue
        seen.add(canon)
        out.append(canon)
    return out


def build_cyp450_bioassay_fixture(n_molecules: int = 6000) -> dict[str, Any]:
    """Synthetic CYP450 inhibition corpus.

    Labels come from a deterministic hidden function of real RDKit descriptors
    plus label noise - a different function per isoenzyme. A model trained on
    this corpus is learning THIS GENERATOR, not CYP450 biology. The ROC-AUC it
    reports is therefore a pipeline smoke test and NOT a biological result.
    """
    from rdkit import Chem
    from rdkit.Chem import Crippen, Descriptors, rdMolDescriptors

    out_dir = settings.raw_dir / "synthetic_cyp450_bioassay"
    out_dir.mkdir(parents=True, exist_ok=True)

    smiles = _enumerate_molecules(n_molecules)
    rng = random.Random(777)

    # (logp coef, tpsa coef, aromatic-ring coef, mw coef, intercept, noise)
    hidden: dict[str, tuple[float, float, float, float, float, float]] = {
        "CYP3A4": (0.95, -0.020, 0.55, 0.0045, -3.1, 0.07),
        "CYP2D6": (0.60, -0.010, 0.30, 0.0020, -2.2, 0.09),
        "CYP2C9": (0.80, -0.025, 0.45, 0.0030, -2.6, 0.08),
        "CYP2C19": (0.70, -0.015, 0.50, 0.0025, -2.5, 0.08),
        "CYP1A2": (0.45, -0.030, 0.95, 0.0010, -2.4, 0.10),
    }

    rows: list[dict[str, Any]] = []
    for i, smi in enumerate(smiles):
        mol = Chem.MolFromSmiles(smi)
        if mol is None:
            continue
        logp = Crippen.MolLogP(mol)
        tpsa = rdMolDescriptors.CalcTPSA(mol)
        arom = rdMolDescriptors.CalcNumAromaticRings(mol)
        mw = Descriptors.MolWt(mol)
        row: dict[str, Any] = {"compound_id": f"SYNCID{i:06d}", "canonical_smiles": smi}
        for enz in ENZYMES:
            a, b, c, d, e, noise = hidden[enz]
            z = a * logp + b * tpsa + c * arom + d * mw + e
            p = 1.0 / (1.0 + pow(2.718281828, -z))
            label = 1 if rng.random() < p else 0
            if rng.random() < noise:  # label noise
                label = 1 - label
            row[enz] = label
        rows.append(row)

    csv_path = out_dir / "cyp450_bioassay_SYNTHETIC.csv"
    with csv_path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["compound_id", "canonical_smiles", *ENZYMES])
        writer.writeheader()
        writer.writerows(rows)

    readme = out_dir / "README_SYNTHETIC.md"
    readme.write_text(
        "# SYNTHETIC CYP450 bioassay corpus - NOT REAL DATA\n\n"
        "The real corpus (PubChem BioAssay AID 1851 / ChEMBL CYP450 exports) could not be\n"
        "downloaded: `pubchem.ncbi.nlm.nih.gov` is not reachable from this build environment.\n\n"
        "## What this file actually is\n\n"
        f"- {len(rows)} molecules enumerated from a {len(_CORES)}-core fragment grammar (RDKit-validated).\n"
        "- Binary labels per isoenzyme drawn from a logistic function of real RDKit descriptors\n"
        "  (MolLogP, TPSA, aromatic ring count, MW), with 7-10% label noise, one function per enzyme.\n\n"
        "## What this means for the models\n\n"
        "A LightGBM model trained here learns the label generator above. Its scaffold-split\n"
        "ROC-AUC measures whether the featurization, split and training code work. **It is not a\n"
        "measure of CYP450 inhibition prediction accuracy and must not be quoted as one.**\n\n"
        "Replace this file with the real PubChem/ChEMBL export and re-run\n"
        "`python -m app.ml.train_cyp450` to get a meaningful number.\n"
    )

    counts = {enz: sum(r[enz] for r in rows) for enz in ENZYMES}
    meta = {
        **BANNER,
        "_STANDS_IN_FOR": "PubChem BioAssay AID 1851 / ChEMBL CYP450 inhibition exports",
        "_LABEL_GENERATOR": "logistic(MolLogP, TPSA, aromatic rings, MW) per enzyme + label noise",
        "n_molecules": len(rows),
        "positives_per_enzyme": counts,
        "csv": csv_path.name,
    }
    (out_dir / "metadata.json").write_text(json.dumps(meta, indent=2))
    log.info("cyp450 bioassay fixture: %d molecules, positives=%s", len(rows), counts)
    return meta


def build_all() -> dict[str, Any]:
    return {
        "imppat": build_imppat_fixture(),
        "hemonc": build_hemonc_fixture(),
        "openfda": build_openfda_fixture(),
        "cyp450_bioassay": build_cyp450_bioassay_fixture(),
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    build_all()
    print("fixtures written to", settings.raw_dir)
