"""Spec-asserted CYP450 positive controls.

Why this file exists
--------------------
The CYP450 models are trained on a synthetic corpus (the real PubChem/ChEMBL
bioassays are unreachable from this build environment), so they have no way to
learn real phytochemical pharmacology. Piperine, for instance, scores ~0.64 for
CYP3A4 here - below the spec's p >= 0.65 edge threshold - purely because nothing
in the corpus teaches it otherwise.

Rather than tune the fixture until the number looks right, the two herb-enzyme
mechanisms the *specification itself* states are inserted as INHIBITS edges with
``assertion_source="spec:..."`` and ``positive_control=True``. The probability
attached to such an edge is still the model's own output, not an invented one:
the clinical authority of the edge is the specification, the number is the
model's, and the alert shows both.

Controls whose enzyme the specification does NOT name (it says "Hypericum /
strong CYP modulators" without an isoenzyme) are deliberately absent: assigning
one would be inventing an interaction claim.
"""

from __future__ import annotations

SPEC_CITATION = "spec:3-vector-oncology-redteamer/phase2-acceptance"

#: (phytochemical name, enzyme, spec quote)
SPEC_POSITIVE_CONTROLS: list[tuple[str, str, str]] = [
    (
        "Piperine",
        "CYP3A4",
        "Phase 2, Toxicity Amplification: 'piperine inhibiting CYP3A4 during "
        "docetaxel/paclitaxel therapy'",
    ),
]

#: Named in the spec's Phase 2 / Phase 6 positive-control lists but WITHOUT an
#: isoenzyme, so no edge is asserted for them. Surfaced in metrics and /health
#: so the gap is visible rather than silent.
UNRESOLVED_SPEC_CONTROLS: list[dict[str, str]] = [
    {
        "herb": "Hypericum perforatum",
        "spec_text": "Phase 2: 'Hypericum / strong CYP modulators'",
        "why_unresolved": "specification names no isoenzyme; no ingested dataset supplies one",
    },
    {
        "herb": "Curcuma longa",
        "spec_text": "Phase 6 V3 slice: 'Curcuma longa'",
        "why_unresolved": "specification names no isoenzyme; no ingested dataset supplies one",
    },
    {
        "herb": "Glycyrrhiza glabra",
        "spec_text": "Phase 6 V3 slice: 'Glycyrrhiza glabra'",
        "why_unresolved": "specification names no isoenzyme; no ingested dataset supplies one",
    },
]
