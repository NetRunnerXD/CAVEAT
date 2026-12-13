"""Real OpenFDA ingestion: drug labels (boxed warnings + CYP450 pharmacology) and
FAERS disproportionality counts.

Mechanism extraction is deliberately conservative. A METABOLIZED_BY edge is only
typed as ``clearance_substrate`` or ``prodrug_activation`` when the label text
itself says so; where a CYP450 is merely mentioned the enzyme is recorded with
mechanism ``unspecified`` and never drives a sabotage alert. Every extracted row
keeps the verbatim sentence it came from, so the dashboard's evidence drawer can
show the clinician the actual label language.

Run with:  python -m app.kg.ingest_openfda
"""

from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Iterable

import httpx

from app.config import settings

log = logging.getLogger(__name__)

LABEL_API = "https://api.fda.gov/drug/label.json"
EVENT_API = "https://api.fda.gov/drug/event.json"
OUT_DIR = settings.raw_dir / "openfda"

PANEL_ENZYMES = ["CYP3A4", "CYP2D6", "CYP2C9", "CYP2C19", "CYP1A2"]
ENZYME_RE = re.compile(r"CYP\s?-?\s?([1-9][A-Z][0-9]{1,2})", re.IGNORECASE)

#: Drugs to pull labels for - the chemo agents used by the regimen table.
DRUGS: list[str] = [
    "cisplatin", "carboplatin", "oxaliplatin", "docetaxel", "paclitaxel",
    "gemcitabine", "fluorouracil", "capecitabine", "irinotecan", "cyclophosphamide",
    "ifosfamide", "doxorubicin", "epirubicin", "etoposide", "methotrexate",
    "pemetrexed", "vinorelbine", "vincristine", "cytarabine", "daunorubicin",
    "imatinib", "dasatinib", "nilotinib", "tamoxifen", "letrozole",
    "anastrozole", "trastuzumab", "rituximab", "bevacizumab", "cetuximab",
    "erlotinib", "gefitinib", "osimertinib", "olaparib", "bortezomib",
    "azacitidine", "mercaptopurine", "topotecan", "bleomycin", "mitomycin",
    "cabazitaxel", "prednisone", "dexamethasone", "hydroxyurea", "sorafenib",
    "sunitinib", "thalidomide", "lenalidomide", "eribulin", "tretinoin",
]

#: Non-chemo concurrent medications screened for FAERS co-report signals.
CONCURRENT_MEDS: list[str] = [
    "warfarin", "furosemide", "gentamicin", "trimethoprim", "ibuprofen",
    "ketoconazole", "clarithromycin", "paroxetine", "allopurinol", "amiodarone",
    "phenytoin", "omeprazole",
]

#: FAERS pairs are only pulled for chemo agents that plausibly co-occur with the
#: meds above; a full cross product would exceed OpenFDA's unauthenticated quota.
FAERS_CHEMO: list[str] = [
    "capecitabine", "fluorouracil", "cisplatin", "carboplatin", "methotrexate",
    "irinotecan", "docetaxel", "paclitaxel", "tamoxifen", "doxorubicin",
    "cyclophosphamide", "imatinib", "gemcitabine", "etoposide", "vincristine",
]

TOP_REACTIONS_PER_PAIR = 10


# --------------------------------------------------------------------------
# labels
# --------------------------------------------------------------------------
def _get(client: httpx.Client, url: str, params: dict[str, Any]) -> dict[str, Any] | None:
    for attempt in range(4):
        try:
            resp = client.get(url, params=params)
        except Exception as exc:
            log.warning("  request error (%s), retrying", exc)
            time.sleep(1.5 * (attempt + 1))
            continue
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code == 404:
            return None  # OpenFDA's "no matches"
        if resp.status_code in (429, 500, 502, 503):
            time.sleep(3 * (attempt + 1))
            continue
        log.warning("  HTTP %s: %s", resp.status_code, resp.text[:160])
        return None
    return None


def _sentences(text: str) -> Iterable[str]:
    for part in re.split(r"(?<=[.;])\s+", text):
        part = part.strip()
        if part:
            yield part


def _classify(sentence: str, enzyme: str) -> tuple[str, float, str] | None:
    """Return (mechanism, pathway_weight, basis) when the sentence states one."""
    s = sentence.lower()
    enz = enzyme.lower()
    if enz.replace("cyp", "") not in s.replace(" ", "").replace("-", "").replace("cyp", ""):
        pass  # enzyme presence already established by the caller

    prodrug = re.search(
        r"(prodrug|bioactivat\w*|is (?:metabolically )?activated|convert\w* (?:in vivo )?to"
        r"|activation of|active metabolite .{0,40}(?:formed|generated|produced))",
        s,
    )
    substrate = re.search(
        r"(metaboli[sz]ed (?:by|via)|is a .{0,20}substrate|substrate (?:of|for)"
        r"|biotransform\w* (?:by|via)|clearance .{0,30}(?:by|via)|oxidi[sz]ed by)",
        s,
    )

    if prodrug and ("convert" in s or "activat" in s or "prodrug" in s):
        mech = "prodrug_activation"
    elif substrate:
        mech = "clearance_substrate"
    else:
        return None

    if re.search(r"(primarily|principally|mainly|predominantly|chiefly|major(?:ly)? )", s):
        return mech, 1.0, "label text says primary pathway"
    if re.search(r"(minor|partly|in part|to a lesser extent|also metaboli)", s):
        return mech, 0.6, "label text says minor pathway"
    return mech, 0.0, "no primary/minor qualifier in label text"


def fetch_labels(client: httpx.Client) -> dict[str, Any]:
    labels: list[dict[str, Any]] = []
    missing: list[str] = []
    for drug in DRUGS:
        data = _get(
            client,
            LABEL_API,
            {"search": f'openfda.generic_name:"{drug}"', "limit": 5},
        )
        if not data or not data.get("results"):
            missing.append(drug)
            log.warning("no label found for %s", drug)
            continue

        # Prefer the record that actually carries a boxed warning / pharmacology.
        results = sorted(
            data["results"],
            key=lambda r: (
                bool(r.get("boxed_warning")),
                bool(r.get("clinical_pharmacology")),
                bool(r.get("drug_interactions")),
            ),
            reverse=True,
        )
        rec = results[0]
        set_id = rec.get("set_id") or (rec.get("openfda", {}).get("spl_set_id") or [None])[0]
        boxed = " ".join(rec.get("boxed_warning", [])).strip()
        pharm = " ".join(rec.get("clinical_pharmacology", []))
        interactions = " ".join(rec.get("drug_interactions", []))
        contra = " ".join(rec.get("contraindications", []))
        warnings = " ".join(rec.get("warnings", []) or rec.get("warnings_and_cautions", []))

        enzyme_rows: dict[tuple[str, str], dict[str, Any]] = {}
        unspecified: dict[str, dict[str, Any]] = {}
        for field_name, blob in (
            ("clinical_pharmacology", pharm),
            ("drug_interactions", interactions),
        ):
            for sentence in _sentences(blob):
                found = {f"CYP{m.group(1).upper()}" for m in ENZYME_RE.finditer(sentence)}
                for enzyme in found:
                    verdict = _classify(sentence, enzyme)
                    if verdict is None:
                        unspecified.setdefault(
                            enzyme,
                            {
                                "enzyme": enzyme,
                                "mechanism": "unspecified",
                                "pathway_weight": 0.0,
                                "weight_basis": "enzyme mentioned, no mechanism stated",
                                "evidence_field": field_name,
                                "evidence_text": sentence[:400],
                            },
                        )
                        continue
                    mech, weight, basis = verdict
                    key = (enzyme, mech)
                    prev = enzyme_rows.get(key)
                    if prev is None or weight > prev["pathway_weight"]:
                        enzyme_rows[key] = {
                            "enzyme": enzyme,
                            "mechanism": mech,
                            "pathway_weight": weight,
                            "weight_basis": basis,
                            "evidence_field": field_name,
                            "evidence_text": sentence[:400],
                        }

        rows = list(enzyme_rows.values())
        # Fill the unqualified weights: sole asserted pathway -> primary (1.0),
        # one of several -> minor (0.6). Recorded, not guessed silently.
        typed = [r for r in rows if r["mechanism"] != "unspecified"]
        for r in typed:
            if r["pathway_weight"] == 0.0:
                if len(typed) == 1:
                    r["pathway_weight"] = 1.0
                    r["weight_basis"] = "sole CYP450 pathway asserted on this label"
                else:
                    r["pathway_weight"] = 0.6
                    r["weight_basis"] = "one of several CYP450 pathways asserted on this label"
        asserted_enzymes = {r["enzyme"] for r in typed}
        rows += [v for k, v in unspecified.items() if k not in asserted_enzymes]

        labels.append(
            {
                "set_id": f"openfda:{set_id}",
                "generic_name": drug,
                "spl_set_id": set_id,
                "spl_version": rec.get("version"),
                "effective_time": rec.get("effective_time"),
                "boxed_warning": boxed,
                "has_boxed_warning": bool(boxed),
                "contraindications_text": contra[:4000],
                "warnings_text": warnings[:4000],
                "drug_interactions_text": interactions[:4000],
                "clinical_pharmacology_cyp450": rows,
                "provenance": "real_download",
            }
        )
        log.info("%s: set_id=%s boxed=%s cyp_rows=%d", drug, set_id, bool(boxed), len(rows))
        time.sleep(0.2)
    return {"labels": labels, "drugs_without_labels": missing}


# --------------------------------------------------------------------------
# FAERS disproportionality
# --------------------------------------------------------------------------
def fetch_faers(client: httpx.Client) -> dict[str, Any]:
    gname = "patient.drug.openfda.generic_name"
    react = "patient.reaction.reactionmeddrapt"

    total_resp = _get(client, EVENT_API, {"search": "_exists_:patient", "limit": 1})
    n_all = int(total_resp["meta"]["results"]["total"]) if total_resp else 0
    log.info("FAERS report universe: %s", n_all)

    reaction_totals: dict[str, int] = {}
    pairs: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []

    for chemo in FAERS_CHEMO:
        for med in CONCURRENT_MEDS:
            query = f'{gname}:"{chemo}" AND {gname}:"{med}"'
            pair_total_resp = _get(client, EVENT_API, {"search": query, "limit": 1})
            if not pair_total_resp:
                skipped.append({"pair": f"{chemo}+{med}", "reason": "no co-reports in FAERS"})
                continue
            n_pair = int(pair_total_resp["meta"]["results"]["total"])
            if n_pair < 3:
                skipped.append({"pair": f"{chemo}+{med}", "reason": f"only {n_pair} co-reports"})
                continue

            counts = _get(
                client,
                EVENT_API,
                {"search": query, "count": f"{react}.exact", "limit": TOP_REACTIONS_PER_PAIR},
            )
            if not counts:
                continue
            for bucket in counts.get("results", []):
                reaction = bucket["term"]
                a = int(bucket["count"])
                if a < 3:
                    continue
                if reaction not in reaction_totals:
                    rt = _get(client, EVENT_API, {"search": f'{react}:"{reaction}"', "limit": 1})
                    reaction_totals[reaction] = (
                        int(rt["meta"]["results"]["total"]) if rt else 0
                    )
                    time.sleep(0.15)
                n_reaction = reaction_totals[reaction]
                b = n_pair - a
                c = max(n_reaction - a, 0)
                d = max(n_all - a - b - c, 0)
                pairs.append(
                    {
                        "chemo_drug": chemo,
                        "concurrent_med": med,
                        "reaction": reaction,
                        "a": a,
                        "b": b,
                        "c": c,
                        "d": d,
                        "n_pair_reports": n_pair,
                        "n_reaction_reports": n_reaction,
                        "n_all_reports": n_all,
                        "report_id": f"openfda:faers:{chemo}+{med}:{reaction}",
                        "provenance": "real_download",
                    }
                )
            log.info("%s+%s: %d co-reports, %d reaction buckets", chemo, med, n_pair, len(counts.get("results", [])))
            time.sleep(0.2)

    return {
        "faers_pairs": pairs,
        "faers_pairs_skipped": skipped,
        "faers_report_universe": n_all,
    }


def ingest(out_dir: Path = OUT_DIR) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=60.0, follow_redirects=True) as client:
        label_payload = fetch_labels(client)
        faers_payload = fetch_faers(client)

    payload = {
        "_PROVENANCE": "real_download",
        "_SOURCE": "openFDA drug/label.json and drug/event.json (FAERS), api.fda.gov",
        "_RETRIEVED_UTC": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "_MECHANISM_EXTRACTION": (
            "Mechanisms are read from label sentences only. CYP450 mentions with no stated "
            "mechanism are recorded as 'unspecified' and never raise a sabotage alert."
        ),
        **label_payload,
        **faers_payload,
    }
    path = out_dir / "openfda_labels_faers.json"
    path.write_text(json.dumps(payload, indent=2))
    log.info(
        "wrote %s: %d labels, %d FAERS pair-reaction rows",
        path,
        len(payload["labels"]),
        len(payload["faers_pairs"]),
    )
    return payload


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    p = ingest()
    print(
        json.dumps(
            {
                "labels": len(p["labels"]),
                "drugs_without_labels": p["drugs_without_labels"],
                "faers_pair_reaction_rows": len(p["faers_pairs"]),
                "faers_report_universe": p["faers_report_universe"],
            },
            indent=2,
        )
    )
