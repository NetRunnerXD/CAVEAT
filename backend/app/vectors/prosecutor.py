"""Vector 1 - the Clinical Prosecutor.

Two independent accusers:

1. Label rules. Each rule in prosecutor_rules.json is bound by build_rules.py to
   a verbatim sentence in the drug's real OpenFDA label. A rule fires only when
   it has both a threshold and that sentence; otherwise it is reported as an
   unresolved check, never as a finding.

2. FAERS disproportionality. For each (chemo drug, concurrent medication) pair
   in the DuckDB faers_pairs table the proportional reporting ratio is

       PRR = [a / (a + b)] / [c / (c + d)]

   with the chi-square of the same 2x2 table. A pair is flagged when
   PRR >= 2.0, chi-square >= 4.0 and the co-report count a >= 3.

A disproportionality signal is a reporting pattern, not a causal claim, and
every flag says so in its own text.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from app.schemas.redteam import EvidenceRef, PatientProfile, ProsecutorFlag
from app.vectors.build_rules import load_bound_rules

log = logging.getLogger(__name__)

PRR_THRESHOLD = 2.0
CHI2_THRESHOLD = 4.0
MIN_CO_REPORTS = 3
# The specification's PRR compares the pair against the whole FAERS database, so
# every reaction the chemotherapy drug causes on its own clears it. A second
# ratio compares the pair against the same drug without the co-medication, and
# only a real excess over that baseline is reported.
MIN_EXCESS_OVER_DRUG_ALONE = 1.5
MAX_REACTIONS_PER_PAIR = 3

LAB_LABEL = {
    "crcl_ml_min": "creatinine clearance",
    "bilirubin_mg_dl": "total bilirubin",
    "anc_k_ul": "absolute neutrophil count",
}
SEVERITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "MODERATE": 2}


@dataclass
class ProsecutorResult:
    flags: list[ProsecutorFlag] = field(default_factory=list)
    unresolved: list[str] = field(default_factory=list)
    rules_evaluated: int = 0
    faers_rows_examined: int = 0


def _norm_list(values: list[str]) -> set[str]:
    return {v.strip().lower() for v in values if v and v.strip()}


def _evidence_for_rule(rule: dict[str, Any]) -> list[EvidenceRef]:
    refs: list[EvidenceRef] = []
    if rule.get("evidence_text"):
        refs.append(
            EvidenceRef(
                # The stored set id may already carry the openfda: prefix.
                ref=(
                    f"{rule['label_set_id']}:{rule['evidence_field']}"
                    if str(rule["label_set_id"]).startswith("openfda:")
                    else f"openfda:{rule['label_set_id']}:{rule['evidence_field']}"
                ),
                kind="openfda_label",
                provenance=rule.get("label_provenance") or "real_download",
                text=rule["evidence_text"],
            )
        )
    if rule["threshold_source"] == "spec":
        refs.append(
            EvidenceRef(
                ref="spec:3-vector-oncology-redteamer/phase3-vector1-thresholds",
                kind="spec_assertion",
                provenance="spec",
                text=rule["threshold_citation"],
            )
        )
    return refs


def _fill_title(rule: dict[str, Any], value: Any) -> str:
    title = rule["title"]
    if "{value}" in title:
        return title.replace("{value}", str(value))
    return title


def evaluate_rules(
    patient: PatientProfile,
    regimen_drugs: list[str],
    rules_doc: dict[str, Any] | None = None,
) -> ProsecutorResult:
    doc = rules_doc or load_bound_rules()
    result = ProsecutorResult()
    drugs = _norm_list(regimen_drugs)
    meds = _norm_list(patient.concurrent_meds)
    comorbidities = _norm_list(patient.comorbidities)
    tested = _norm_list(patient.biomarkers_tested)

    for rule in doc["rules"]:
        if rule["drug"].lower() not in drugs:
            continue
        result.rules_evaluated += 1

        if not rule["enabled"]:
            result.unresolved.append(
                f"{rule['drug'].title()}: I could not check {rule['check_description']}, "
                f"because {rule['disabled_reason']}."
            )
            continue

        check = rule["check"]
        fired = False
        observed_value: Any = None

        if check in {"lab_below", "lab_above", "lab_in_range", "lab_present_advisory"}:
            lab = rule["lab"]
            value = getattr(patient.labs, lab, None)
            if value is None:
                result.unresolved.append(
                    f"{rule['drug']}: no {LAB_LABEL[lab]} was supplied, so the limit "
                    f"{rule['threshold_value']} {rule.get('threshold_units', '')}".rstrip()
                    + " could not be checked"
                )
                continue
            observed_value = value
            if check == "lab_below":
                fired = value < rule["threshold_value"]
            elif check == "lab_above":
                fired = value > rule["threshold_value"]
            elif check == "lab_in_range":
                fired = rule["range_low"] <= value <= rule["range_high"]
            else:  # lab_present_advisory: the value exists but no numeric bound does
                fired = True

        elif check == "comorbidity_present":
            fired = rule["comorbidity"].lower() in comorbidities
            observed_value = rule["comorbidity"]

        elif check == "concurrent_med_present":
            hits = sorted(meds & _norm_list(rule["concurrent_meds"]))
            fired = bool(hits)
            observed_value = ", ".join(hits)

        elif check == "biomarker_missing":
            aliases = _norm_list([rule["biomarker"], *rule.get("biomarker_aliases", [])])
            fired = not (tested & aliases)
            observed_value = rule["biomarker"]

        else:
            result.unresolved.append(f"{rule['id']}: unknown check type {check!r}; not evaluated")
            continue

        if not fired:
            continue

        refs = _evidence_for_rule(rule)
        if not refs:
            result.unresolved.append(
                f"{rule['id']} matched but carries no citation, so it was suppressed"
            )
            continue

        result.flags.append(
            ProsecutorFlag(
                id=rule["id"],
                vector="V1_CLINICAL",
                severity=rule["severity"],
                title=_fill_title(rule, observed_value),
                mechanism=rule["mechanism"],
                recommended_action=rule["recommended_action"],
                evidence_refs=[r.ref for r in refs],
                evidence=refs,
            )
        )
    return result


def _chi_square(a: int, b: int, c: int, d: int) -> float:
    n = a + b + c + d
    row1, row2, col1, col2 = a + b, c + d, a + c, b + d
    if n == 0 or min(row1, row2, col1, col2) == 0:
        return 0.0
    return n * (a * d - b * c) ** 2 / (row1 * row2 * col1 * col2)


def _prr(a: int, b: int, c: int, d: int) -> float | None:
    if (a + b) == 0 or (c + d) == 0:
        return None
    unexposed = c / (c + d)
    if unexposed == 0:
        return None
    return (a / (a + b)) / unexposed


def evaluate_faers(duck, regimen_drugs: list[str], concurrent_meds: list[str]) -> ProsecutorResult:
    """Flags co-reporting signals between the regimen's drugs and the patient's own meds."""
    result = ProsecutorResult()
    if not concurrent_meds:
        return result
    if duck is None:
        result.unresolved.append(
            "FAERS co-reporting was not analysed: the adverse-event table is not loaded"
        )
        return result

    try:
        rows = duck.execute(
            """
            SELECT chemo_drug, concurrent_med, reaction, a, b, c, d, report_id, provenance,
                   excess_vs_drug_alone, a_drug_alone
            FROM faers_pairs
            WHERE lower(chemo_drug) = ANY(?) AND lower(concurrent_med) = ANY(?)
            """,
            [[d.lower() for d in regimen_drugs], [m.lower() for m in concurrent_meds]],
        ).fetchall()
    except Exception as exc:  # table missing or schema drift
        result.unresolved.append(f"FAERS co-reporting was not analysed: {exc}")
        return result

    result.faers_rows_examined = len(rows)

    # Gate on the specification's criteria first, then keep only the reactions
    # that stand out from the drug on its own, worst first, a few per pair.
    passing: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for chemo, med, reaction, a, b, c, d, report_id, provenance, excess, a_alone in rows:
        a, b, c, d = int(a), int(b), int(c), int(d)
        if a < MIN_CO_REPORTS:
            continue
        prr = _prr(a, b, c, d)
        if prr is None:
            continue
        chi2 = _chi_square(a, b, c, d)
        if prr < PRR_THRESHOLD or chi2 < CHI2_THRESHOLD:
            continue
        if excess is None:
            result.unresolved.append(
                f"{chemo} with {med}: {reaction.lower()} is over-reported against the whole "
                "FAERS database, but how often it is reported for "
                f"{chemo} on its own could not be established, so it was not raised as a finding"
            )
            continue
        if float(excess) < MIN_EXCESS_OVER_DRUG_ALONE:
            continue
        passing.setdefault((chemo, med), []).append(
            {
                "reaction": reaction,
                "a": a, "b": b, "c": c, "d": d,
                "prr": prr, "chi2": chi2,
                "excess": float(excess),
                "a_alone": int(a_alone) if a_alone is not None else None,
                "report_id": report_id,
                "provenance": provenance,
            }
        )

    for (chemo, med), hits in passing.items():
        hits.sort(key=lambda h: -h["excess"])
        held_back = max(0, len(hits) - MAX_REACTIONS_PER_PAIR)
        for hit in hits[:MAX_REACTIONS_PER_PAIR]:
            reaction = hit["reaction"]
            a, b, c, d = hit["a"], hit["b"], hit["c"], hit["d"]
            prr, chi2, excess = hit["prr"], hit["chi2"], hit["excess"]
            report_id, provenance = hit["report_id"], hit["provenance"]
            severity = "HIGH" if (excess >= 3.0 and a >= 10) else "MODERATE"
            ref = EvidenceRef(
                ref=report_id or f"faers:{chemo}+{med}:{reaction}",
                kind="openfda_faers",
                provenance=provenance,
                text=(
                    f"FAERS 2x2 for {chemo} with {med}: a={a} reports of {reaction.lower()} on "
                    f"the pair, b={b} other reactions on the pair, c={c} reports of "
                    f"{reaction.lower()} without the pair, d={d} remaining reports. "
                    f"PRR {prr:.2f}, chi-square {chi2:.1f}. Against {chemo} without {med}, the "
                    f"reaction is reported {excess:.1f} times as often."
                ),
            )
            extra = (
                f" {held_back} further reaction(s) for this pair also cleared both tests."
                if held_back
                else ""
            )
            result.flags.append(
                ProsecutorFlag(
                    id=f"v1_faers_{chemo}_{med}_{reaction}".lower().replace(" ", "_")[:120],
                    vector="V1_CLINICAL",
                    severity=severity,
                    title=(
                        f"{reaction.title()} is reported {excess:.1f} times as often when "
                        f"{med} is taken with {chemo}"
                    ),
                    mechanism=(
                        f"In FDA adverse-event reports, {reaction.lower()} appears {excess:.1f} "
                        f"times as often among the {a} reports naming both {chemo} and {med} as "
                        f"it does among reports of {chemo} without {med} (PRR {prr:.1f} against "
                        f"the whole database, chi-square {chi2:.0f}). This is a reporting "
                        "pattern, not evidence that the combination caused it." + extra
                    ),
                    recommended_action=(
                        f"Review whether {med} can be held, substituted or monitored more "
                        f"closely while {chemo} is given, and watch for {reaction.lower()}."
                    ),
                    evidence_refs=[ref.ref],
                    evidence=[ref],
                )
            )
    return result


def prosecute(
    patient: PatientProfile,
    regimen_drugs: list[str],
    duck=None,
    rules_doc: dict[str, Any] | None = None,
) -> ProsecutorResult:
    rules = evaluate_rules(patient, regimen_drugs, rules_doc)
    faers = evaluate_faers(duck, regimen_drugs, patient.concurrent_meds)
    return ProsecutorResult(
        flags=sorted(rules.flags + faers.flags, key=lambda f: SEVERITY_ORDER[f.severity]),
        unresolved=rules.unresolved + faers.unresolved,
        rules_evaluated=rules.rules_evaluated,
        faers_rows_examined=faers.faers_rows_examined,
    )
