"""Binds each Vector 1 rule to live label evidence.

Reads prosecutor_rules.json, looks each rule's ``evidence_query`` up in the
downloaded OpenFDA label for that drug, and writes
data/processed/prosecutor_rules_bound.json with the verbatim sentence and the
real set ID attached.

A rule whose evidence sentence is no longer present in the label is marked
``evidence_found: false`` and is disabled, rather than citing text that is not
there any more.

Run with:  python -m app.vectors.build_rules
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from app.config import settings

log = logging.getLogger(__name__)

RULES_SRC = Path(__file__).with_name("prosecutor_rules.json")
BOUND_OUT = settings.processed_dir / "prosecutor_rules_bound.json"
LABEL_FIELDS = (
    "boxed_warning",
    "contraindications_text",
    "warnings_text",
    "drug_interactions_text",
)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _find_sentence(label: dict[str, Any], query: str) -> tuple[str, str] | None:
    needle = _norm(query)
    for field in LABEL_FIELDS:
        blob = label.get(field) or ""
        for sentence in re.split(r"(?<=[.;])\s+", blob):
            if needle in _norm(sentence):
                return field, re.sub(r"\s+", " ", sentence).strip()
    return None


def build() -> dict[str, Any]:
    spec = json.loads(RULES_SRC.read_text())
    labels_path = settings.raw_dir / "openfda" / "openfda_labels_faers.json"
    if labels_path.exists():
        payload = json.loads(labels_path.read_text())
        provenance = payload.get("_PROVENANCE", "real_download")
    else:
        payload = json.loads(
            (settings.raw_dir / "synthetic_openfda" / "openfda_labels_faers.json").read_text()
        )
        provenance = "SYNTHETIC_FIXTURE"
    labels = {label["generic_name"]: label for label in payload["labels"]}

    bound: list[dict[str, Any]] = []
    for rule in spec["rules"]:
        out = dict(rule)
        label = labels.get(rule["drug"])
        out["label_set_id"] = label["set_id"] if label else None
        out["label_provenance"] = provenance if label else None

        hit = _find_sentence(label, rule["evidence_query"]) if label else None
        if hit:
            out["evidence_field"], out["evidence_text"] = hit
            out["evidence_found"] = True
        else:
            out["evidence_field"] = None
            out["evidence_text"] = None
            out["evidence_found"] = False
            log.warning(
                "rule %s: evidence sentence not found in the %s label - rule disabled",
                rule["id"],
                rule["drug"],
            )

        # A rule is live only with both a threshold and its evidence.
        out["enabled"] = bool(out["evidence_found"]) and rule["threshold_value"] is not None
        if not out["enabled"]:
            out["disabled_reason"] = (
                "the sentence it cites is not in the captured label sections, which are "
                "stored truncated at 4000 characters each"
                if not out["evidence_found"]
                else f"no source supplies the number. The {rule['threshold_citation']}"
            )
        bound.append(out)

    result = {
        "_GENERATED_FROM": str(RULES_SRC),
        "_LABEL_SOURCE": str(labels_path if labels_path.exists() else "synthetic fixture"),
        "_LABEL_PROVENANCE": provenance,
        "enabled_rules": sum(1 for r in bound if r["enabled"]),
        "disabled_rules": [
            {"id": r["id"], "reason": r["disabled_reason"]} for r in bound if not r["enabled"]
        ],
        "rules": bound,
    }
    settings.processed_dir.mkdir(parents=True, exist_ok=True)
    BOUND_OUT.write_text(json.dumps(result, indent=2))
    log.info("bound %d rules (%d enabled) -> %s", len(bound), result["enabled_rules"], BOUND_OUT)
    return result


def load_bound_rules() -> dict[str, Any]:
    if not BOUND_OUT.exists():
        return build()
    return json.loads(BOUND_OUT.read_text())


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    r = build()
    print(json.dumps({k: v for k, v in r.items() if k != "rules"}, indent=2))
