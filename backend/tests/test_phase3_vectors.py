"""Phase 3 acceptance tests: the three vectors and the verifier's citation check."""

from __future__ import annotations

import json

import pytest

from app.schemas.redteam import AnalyzeRequest
from app.state import AppState
from app.vectors import engine, herb_guard, llm_verifier, mutator, prosecutor
from app.vectors.build_rules import load_bound_rules
from app.vectors.prompts import SYSTEM_PROMPT


@pytest.fixture(scope="module")
def state() -> AppState:
    s = AppState()
    s.load()
    assert s.kg is not None, f"the knowledge graph did not load: {s.load_errors}"
    return s


def _request(**overrides) -> AnalyzeRequest:
    base = {
        "patient": {
            "age": 61,
            "sex": "M",
            "cancer_condition_id": "cond:gallbladder_ca",
            "treatment_line": "1L",
            "labs": {"crcl_ml_min": 52.0, "bilirubin_mg_dl": 0.9, "anc_k_ul": 1.2},
            "biomarkers_tested": [],
            "comorbidities": [],
            "concurrent_meds": [],
        },
        "proposed_regimen_id": "reg:gemcitabine_cisplatin",
        "stockout_drugs": [],
        "patient_herbs": [],
    }
    base.update(overrides)
    return AnalyzeRequest.model_validate(base)


# --- Vector 1 --------------------------------------------------------------


def test_every_enabled_rule_cites_real_label_text() -> None:
    doc = load_bound_rules()
    assert doc["enabled_rules"] >= 10
    for rule in doc["rules"]:
        if not rule["enabled"]:
            assert rule["disabled_reason"], f"{rule['id']} is disabled with no reason"
            continue
        assert rule["evidence_found"] is True
        assert rule["evidence_text"], f"{rule['id']} is enabled with no evidence text"
        assert rule["label_set_id"], f"{rule['id']} is enabled with no label set id"
        # The sentence must actually contain what the rule says it looked for.
        needle = " ".join(rule["evidence_query"].lower().split())
        haystack = " ".join(rule["evidence_text"].lower().split())
        assert needle in haystack, f"{rule['id']} cites a sentence that lacks its own query"


def test_rule_without_a_threshold_is_unresolved_not_a_finding(state: AppState) -> None:
    """The docetaxel ULN rule has no number any source supplies, so it must never fire."""
    request = _request(
        patient={
            "age": 55,
            "sex": "F",
            "cancer_condition_id": "cond:breast_ca",
            "treatment_line": "1L",
            "labs": {"bilirubin_mg_dl": 1.4, "anc_k_ul": 4.0},
            "biomarkers_tested": [],
            "comorbidities": [],
            "concurrent_meds": [],
        },
        proposed_regimen_id="reg:tc_breast",
    )
    result = engine.analyze(request, state, run_llm=False)
    assert not any(f.id == "v1_docetaxel_bilirubin_uln" for f in result.prosecutor_flags)
    assert any("upper limit of normal" in u.lower() for u in result.unresolved_checks)


def test_lab_rules_fire_on_the_threshold_side_only(state: AppState) -> None:
    rules = load_bound_rules()
    below = prosecutor.evaluate_rules(
        _request().patient, ["cisplatin", "gemcitabine"], rules
    ).flags
    assert any(f.id == "v1_cisplatin_crcl" for f in below), "CrCl 52 should trip the 60 floor"

    healthy = _request(
        patient={
            "age": 61,
            "sex": "M",
            "cancer_condition_id": "cond:gallbladder_ca",
            "treatment_line": "1L",
            "labs": {"crcl_ml_min": 95.0, "bilirubin_mg_dl": 0.6, "anc_k_ul": 4.2},
            "biomarkers_tested": [],
            "comorbidities": [],
            "concurrent_meds": [],
        }
    ).patient
    above = prosecutor.evaluate_rules(healthy, ["cisplatin", "gemcitabine"], rules).flags
    assert not any(f.id == "v1_cisplatin_crcl" for f in above)


def test_faers_flags_clear_both_the_spec_gate_and_the_drug_baseline(state: AppState) -> None:
    """A reaction the drug causes on its own must not be reported as an interaction."""
    patient = _request(
        patient={
            "age": 61,
            "sex": "F",
            "cancer_condition_id": "cond:breast_ca",
            "treatment_line": "1L",
            "labs": {"anc_k_ul": 4.0},
            "biomarkers_tested": [],
            "comorbidities": [],
            "concurrent_meds": ["warfarin"],
        }
    ).patient
    result = prosecutor.evaluate_faers(state.duck, ["docetaxel"], patient.concurrent_meds)
    titles = " ".join(f.title.lower() for f in result.flags)
    assert "alopecia" not in titles, "docetaxel's own alopecia must not read as a warfarin signal"
    # No disproportionality signal is ever critical on its own.
    assert all(f.severity in {"HIGH", "MODERATE"} for f in result.flags)
    # At most three reactions per pair reach the brief.
    assert len(result.flags) <= prosecutor.MAX_REACTIONS_PER_PAIR


def test_the_capecitabine_warfarin_signal_is_found(state: AppState) -> None:
    """The pair with its own boxed warning must surface, and by its real mechanism."""
    patient = _request(
        patient={
            "age": 66,
            "sex": "M",
            "cancer_condition_id": "cond:colorectal_ca",
            "treatment_line": "1L",
            "labs": {},
            "biomarkers_tested": ["DPYD"],
            "comorbidities": [],
            "concurrent_meds": ["warfarin"],
        }
    ).patient
    result = prosecutor.prosecute(patient, ["capecitabine"], duck=state.duck)
    ids = {f.id for f in result.flags}
    assert "v1_capecitabine_vka" in ids, "the boxed-warning rule must fire"
    boxed = next(f for f in result.flags if f.id == "v1_capecitabine_vka")
    assert boxed.severity == "CRITICAL"
    assert "coagulation" in " ".join(e.text or "" for e in boxed.evidence).lower()


# --- Vector 2 --------------------------------------------------------------


def test_stockout_returns_ranked_substitutes_with_no_stocked_out_drug(state: AppState) -> None:
    request = _request(stockout_drugs=["cisplatin"])
    result = engine.analyze(request, state, run_llm=False)

    assert len(result.shortage_substitutes) >= 3, "the spec asks for a top-3 ranking"
    for sub in result.shortage_substitutes:
        assert "cisplatin" not in [d.lower() for d in sub.drugs]
        assert sub.stock_safe is True
        b = sub.penalty_breakdown
        recomputed = mutator.penalty_score(b.intent_gap, b.evidence_gap, b.toxicity_delta)
        assert abs(recomputed - sub.penalty_score) < 1e-9, "the penalty must be reproducible"
        assert sub.evidence_refs, "every substitute must carry a citation"

    scores = [s.penalty_score for s in result.shortage_substitutes]
    assert scores == sorted(scores), "substitutes must be ranked, lower penalty first"


def test_penalty_formula_matches_the_specification() -> None:
    assert mutator.intent_gap("curative", "curative") == 0.0
    assert mutator.intent_gap("curative", "palliative") == 1.0
    # Equal study counts mean no evidence gap; fewer studies mean a positive gap.
    assert mutator.evidence_gap(14, 14) == 0.0
    assert mutator.evidence_gap(3, 30) > 0.0
    assert mutator.evidence_gap(50, 14) == 0.0, "more evidence is clamped, never negative"
    assert mutator.toxicity_delta(0) == 0.0
    assert mutator.toxicity_delta(99) == 1.0
    assert mutator.penalty_score(1.0, 1.0, 1.0) == 1.0
    assert mutator.penalty_score(0.0, 1.0, 0.0) == 0.35


def test_no_stockout_means_no_substitutes(state: AppState) -> None:
    result = engine.analyze(_request(), state, run_llm=False)
    assert result.shortage_substitutes == []


def test_a_stockout_outside_the_regimen_is_explained(state: AppState) -> None:
    result = engine.analyze(_request(stockout_drugs=["vincristine"]), state, run_llm=False)
    assert result.shortage_substitutes == []
    assert any("out of stock" in u for u in result.unresolved_checks)


# --- Vector 3 --------------------------------------------------------------


def test_piperine_docetaxel_path_is_found_and_scored(state: AppState) -> None:
    result = herb_guard.guard(state.kg, state.herb_index, ["black pepper"], ["docetaxel"])
    assert result.alerts, "the spec's own worked example must be found"
    alert = result.alerts[0]
    assert alert.herb == "Piper nigrum"
    assert alert.phytochemical == "Piperine"
    assert alert.enzyme == "CYP3A4"
    assert alert.failure_mode == "TOXICITY_AMPLIFICATION"
    assert alert.inhibition_prob >= herb_guard.CRITICAL_PROB
    assert alert.severity == "CRITICAL"
    # Risk(h,d) = P_inhib * W_enzyme
    assert abs(alert.path_risk_score - alert.inhibition_prob * alert.enzyme_weight) < 1e-6


def test_every_herb_alert_carries_its_whole_provenance_chain(state: AppState) -> None:
    result = herb_guard.guard(
        state.kg, state.herb_index, ["black pepper", "turmeric"], ["docetaxel", "paclitaxel"]
    )
    for alert in result.alerts:
        kinds = {e.kind for e in alert.evidence}
        assert "cyp450_model" in kinds or "spec_assertion" in kinds
        assert "openfda_label" in kinds, "the enzyme-drug claim must cite the drug's label"
        assert "imppat_phytochemical" in kinds, "the herb-compound claim must cite its source"
        synthetic = [e.ref for e in alert.evidence if e.provenance == "SYNTHETIC_FIXTURE"]
        if synthetic:
            assert any(
                e.kind == "imppat_phytochemical" for e in alert.evidence if e.ref in synthetic
            ), "only the herb record may be a fixture here"


def test_an_unknown_herb_is_reported_not_ignored(state: AppState) -> None:
    result = herb_guard.guard(state.kg, state.herb_index, ["not-a-real-herb"], ["docetaxel"])
    assert result.alerts == []
    assert any("not-a-real-herb" in u for u in result.unresolved)


def test_the_subgraph_has_four_columns_in_order(state: AppState) -> None:
    result = engine.analyze(
        _request(patient_herbs=["black pepper"], proposed_regimen_id="reg:tc_breast"), state, run_llm=False
    )
    columns = {n.column for n in result.sabotage_subgraph.nodes}
    assert columns == {0, 1, 2, 3}, "herb, phytochemical, enzyme and drug columns must all appear"
    by_id = {n.id: n for n in result.sabotage_subgraph.nodes}
    for edge in result.sabotage_subgraph.edges:
        assert edge.source in by_id and edge.target in by_id


# --- The verifier ----------------------------------------------------------


def test_system_prompt_is_the_specification_text_verbatim() -> None:
    for line in (
        "You are an adversarial Oncology Safety Prosecutor auditing a proposed",
        "You receive ONLY verified JSON evidence from OpenFDA, FAERS, HemOnc, and",
        "1. Never invent drug interactions, lab cutoffs, or clinical trials not present",
        "2. Rank every verified issue by clinical lethality: CRITICAL, HIGH, MODERATE.",
        '4. If no issues exist in INPUT_EVIDENCE, return status="CLEAR" with an empty',
        "Output valid JSON matching the AdversarialBrief schema only.",
    ):
        assert line in SYSTEM_PROMPT


def test_citation_check_rejects_an_invented_source(monkeypatch, state: AppState) -> None:
    """The zero-hallucination test: a source_id not in the input must be refused."""
    findings = json.loads(
        engine.analyze(
            _request(patient_herbs=["black pepper"], stockout_drugs=["cisplatin"]),
            state,
            run_llm=False,
        ).model_dump_json()
    )
    allowed = llm_verifier.collect_source_ids(findings)
    assert allowed, "the deterministic findings must carry citable source ids"

    invented = json.dumps(
        {
            "status": "ISSUES_FOUND",
            "narrative": "n",
            "flags": [
                {
                    "severity": "CRITICAL",
                    "failure_mechanism": "m",
                    "clinician_action": "a",
                    "source_id": "openfda:this-set-id-does-not-exist",
                }
            ],
        }
    )
    monkeypatch.setattr(llm_verifier, "_call_gemini", lambda *a, **k: (invented, None))
    monkeypatch.setattr(
        llm_verifier.get_settings(), "GEMINI_API_KEY", "test-key", raising=False
    )
    verification = llm_verifier.verify(findings)
    assert verification.citation_check_passed is False
    assert verification.invented_source_ids == ["openfda:this-set-id-does-not-exist"]
    assert verification.narrative is None, "a brief that invents a source must be discarded"


def test_citation_check_accepts_a_real_source(monkeypatch, state: AppState) -> None:
    findings = json.loads(
        engine.analyze(_request(patient_herbs=["black pepper"]), state, run_llm=False).model_dump_json()
    )
    real = sorted(llm_verifier.collect_source_ids(findings))[0]
    reply = json.dumps(
        {
            "status": "ISSUES_FOUND",
            "narrative": "Hold the herb.",
            "flags": [
                {
                    "severity": "CRITICAL",
                    "failure_mechanism": "m",
                    "clinician_action": "a",
                    "source_id": real,
                }
            ],
        }
    )
    monkeypatch.setattr(llm_verifier, "_call_gemini", lambda *a, **k: (reply, None))
    monkeypatch.setattr(
        llm_verifier.get_settings(), "GEMINI_API_KEY", "test-key", raising=False
    )
    verification = llm_verifier.verify(findings)
    assert verification.citation_check_passed is True
    assert verification.invented_source_ids == []
    assert verification.narrative and real in verification.narrative


def test_missing_key_degrades_without_losing_findings(monkeypatch, state: AppState) -> None:
    settings = llm_verifier.get_settings()
    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini", raising=False)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "", raising=False)
    result = engine.analyze(
        _request(patient_herbs=["black pepper"], stockout_drugs=["cisplatin"]), state
    )
    assert result.llm_verification.status == "NOT_RUN"
    assert "GEMINI_API_KEY" in (result.llm_verification.detail or "")
    assert result.prosecutor_flags or result.herb_sabotage_alerts
    assert result.shortage_substitutes, "the deterministic vectors must still run"


# --- The whole brief -------------------------------------------------------


def test_a_patient_with_a_stockout_and_a_herb_gets_all_three_vectors(state: AppState) -> None:
    result = engine.analyze(
        _request(
            stockout_drugs=["cisplatin"],
            patient_herbs=["black pepper"],
            patient={
                "age": 61,
                "sex": "M",
                "cancer_condition_id": "cond:gallbladder_ca",
                "treatment_line": "1L",
                "labs": {"crcl_ml_min": 52.0, "bilirubin_mg_dl": 0.9, "anc_k_ul": 1.2},
                "biomarkers_tested": [],
                "comorbidities": ["chronic_kidney_disease"],
                "concurrent_meds": ["warfarin"],
            },
        ),
        state,
        run_llm=False,
    )
    assert result.prosecutor_flags, "Vector 1 produced nothing"
    assert result.shortage_substitutes, "Vector 2 produced nothing"
    assert result.overall_risk in {"CRITICAL", "HIGH", "MODERATE"}
    assert result.data_provenance.sources, "the brief must say where its data came from"
    assert "Clinician Verification Required" in result.disclaimer


def test_provenance_notice_names_every_fixture(state: AppState) -> None:
    result = engine.analyze(_request(patient_herbs=["black pepper"]), state, run_llm=False)
    notice = result.data_provenance
    for source, provenance in notice.sources.items():
        if provenance == "SYNTHETIC_FIXTURE":
            assert source in notice.synthetic_sources
    if notice.synthetic_sources:
        assert notice.warning and "synthetic" in notice.warning.lower()
    for source in notice.blocked_sources:
        assert notice.blocked_sources[source], f"{source} is blocked with no reason given"


def test_a_spec_asserted_metabolism_step_is_not_called_a_real_download(state):
    """Tamoxifen's CYP2D6 activation step comes from the specification, not a label.

    Citing it as real_download would put a false provenance in the evidence
    drawer, and the spec-asserted path is the only one that reaches the
    EFFICACY_NEUTRALIZATION branch, so it has to stay honest.
    """
    result = herb_guard.guard(
        state.kg, state.herb_index or {}, ["Piper nigrum"], ["tamoxifen"]
    )
    assert result.alerts, "the tamoxifen CYP2D6 path produced no alert"
    alert = result.alerts[0]
    assert alert.failure_mode == "EFFICACY_NEUTRALIZATION"
    metabolism = [ref for ref in alert.evidence if ref.ref.startswith("spec:")]
    assert metabolism, "the metabolism step is not cited at all"
    assert all(ref.provenance == "spec" for ref in metabolism)
    assert all(ref.kind == "spec_assertion" for ref in metabolism)
