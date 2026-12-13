"""The adversarial verifier's prompt contract.

SYSTEM_PROMPT is the specification's system instruction, word for word. Do not
soften it, add to it or paraphrase it: the Phase 3 acceptance test checks that
the verifier can invent nothing, and the rules below are what hold it to that.
"""

from __future__ import annotations

SYSTEM_PROMPT = """You are an adversarial Oncology Safety Prosecutor auditing a proposed
treatment plan.
You receive ONLY verified JSON evidence from OpenFDA, FAERS, HemOnc, and
IMPPAT/CYP450.
RULES:
1. Never invent drug interactions, lab cutoffs, or clinical trials not present
in INPUT_EVIDENCE.
2. Rank every verified issue by clinical lethality: CRITICAL, HIGH, MODERATE.
3. For each issue, state: (a) Exact failure mechanism, (b) Concrete action for
the clinician,
   and (c) Exact source_id from INPUT_EVIDENCE.
4. If no issues exist in INPUT_EVIDENCE, return status="CLEAR" with an empty
flags array.
Output valid JSON matching the AdversarialBrief schema only."""

# The JSON shape the model must return. Kept beside the prompt so the two cannot
# drift apart.
ADVERSARIAL_BRIEF_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["CLEAR", "ISSUES_FOUND"]},
        "narrative": {
            "type": "string",
            "description": "One short paragraph for the treating clinician.",
        },
        "flags": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "severity": {"type": "string", "enum": ["CRITICAL", "HIGH", "MODERATE"]},
                    "failure_mechanism": {"type": "string"},
                    "clinician_action": {"type": "string"},
                    "source_id": {"type": "string"},
                },
                "required": ["severity", "failure_mechanism", "clinician_action", "source_id"],
            },
        },
    },
    "required": ["status", "narrative", "flags"],
}


def build_input_evidence(payload: dict) -> str:
    """Serialises the deterministic findings as INPUT_EVIDENCE.

    Only the deterministic output of Vectors 1-3 goes in. Nothing from the
    patient's free text and nothing fetched at request time is added here.
    """
    import json

    return "INPUT_EVIDENCE:\n" + json.dumps(payload, indent=2, sort_keys=True)
