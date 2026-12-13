"""Drug-enzyme mechanisms stated by the build specification itself.

The real OpenFDA labels were downloaded and parsed successfully, and they yield
26 typed CYP450 rows - all of them ``clearance_substrate``. None of the 49
labels phrases any mechanism as prodrug activation: tamoxifen's own label says
it is "extensively metabolized by CYP450 enzymes, including CYP3A, CYP2D6,
CYP2C9", which is metabolism language, not activation language. A search of
every label for prodrug / bioactivation / active-metabolite wording found
nothing for tamoxifen.

The specification does state that mechanism, and the EFFICACY_NEUTRALIZATION
failure mode depends on it, so it is carried here as an explicitly
spec-sourced assertion rather than being either invented or silently dropped.

Nothing else is added. Mechanisms the specification does not state are left to
whatever the labels actually say.
"""

from __future__ import annotations

SPEC_CITATION = "spec:3-vector-oncology-redteamer/phase1-canonical-edge-tuples"

#: (drug, enzyme, mechanism, pathway_weight, spec quote)
SPEC_DRUG_ENZYME_ASSERTIONS: list[tuple[str, str, str, float, str]] = [
    (
        "tamoxifen",
        "CYP2D6",
        "prodrug_activation",
        1.0,
        'Phase 1 canonical edge tuple: ("drug:tamoxifen", "enz:CYP2D6", '
        '{"rel": "METABOLIZED_BY", "mechanism": "prodrug_activation", ...}); '
        "Phase 2: 'CYP2D6 inhibition blocking tamoxifen conversion to endoxifen'",
    ),
]
