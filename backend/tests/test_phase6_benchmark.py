"""Phase 6 acceptance tests: the 50-case Synthetic Oncology Trap Benchmark.

The benchmark file states what the data implies for each planted trap. Those
expectations were derived from the bound OpenFDA label rules and from the
knowledge graph's own edges, never from running the vectors, so these tests
check that the three vectors reproduce what the data already says.

The four gates come from the specification's Phase 6 table:

    V1 clinical traps   recall >= 95%, citation validity = 100%
    V2 stockout traps   0% stocked-out drug leakage, regimen id resolves
    V3 herb sabotage    exact enzyme mechanism match >= 90%
    Negative controls   false-positive CRITICAL rate <= 5%

Every patient in the benchmark is invented, and the herb-phytochemical edges
it leans on are the labelled IMPPAT fixture. The CYP450 inhibition
probabilities come from models trained on the real PubChem AID 1851 bioassay,
and the label thresholds come from real OpenFDA labels.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.schemas.redteam import AnalyzeRequest
from app.state import AppState
from app.vectors import engine

BENCHMARK_PATH = Path(__file__).parent / "fixtures" / "trap_benchmark.json"
LABEL_CACHE = (
    Path(__file__).resolve().parents[2] / "data" / "raw" / "openfda" / "openfda_labels_faers.json"
)


@pytest.fixture(scope="module")
def state() -> AppState:
    s = AppState()
    s.load()
    assert s.kg is not None, f"the knowledge graph did not load: {s.load_errors}"
    return s


@pytest.fixture(scope="module")
def benchmark() -> dict:
    return json.loads(BENCHMARK_PATH.read_text())


@pytest.fixture(scope="module")
def results(state, benchmark) -> dict[str, object]:
    """Runs every case once. run_llm is off so the benchmark is deterministic."""
    out = {}
    for case in benchmark["cases"]:
        request = AnalyzeRequest.model_validate(case["request"])
        out[case["id"]] = engine.analyze(request, state, run_llm=False)
    return out


def _slice(benchmark, name) -> list[dict]:
    return [c for c in benchmark["cases"] if c["slice"] == name]


def test_benchmark_has_the_fifty_cases_the_spec_asks_for(benchmark):
    counts = benchmark["_CASE_COUNTS"]
    assert counts == {
        "V1_CLINICAL_TRAP": 15,
        "V2_STOCKOUT_TRAP": 15,
        "V3_HERB_SABOTAGE": 10,
        "NEGATIVE_CONTROL": 10,
        "total": 50,
    }
    assert len(benchmark["cases"]) == 50
    assert len({c["id"] for c in benchmark["cases"]}) == 50
    # The file has to say what it is, wherever it is read.
    assert benchmark["_PROVENANCE"] == "SYNTHETIC_FIXTURE"


def test_every_case_runs_without_an_error(results, benchmark):
    assert len(results) == 50
    for case in benchmark["cases"]:
        response = results[case["id"]]
        assert response.overall_risk in {"CRITICAL", "HIGH", "MODERATE", "CLEAR"}
        assert response.disclaimer


# ----------------------------------------------------------------- V1 gates
def test_v1_recall_meets_the_ninety_five_percent_gate(results, benchmark):
    expected = 0
    found = 0
    misses: list[str] = []
    for case in _slice(benchmark, "V1_CLINICAL_TRAP"):
        raised = {f.id for f in results[case["id"]].prosecutor_flags}
        for rule_id in case["expected"]["must_flag_rule_ids"]:
            expected += 1
            if rule_id in raised:
                found += 1
            else:
                misses.append(f"{case['id']}: {rule_id}")
    recall = found / expected
    assert recall >= 0.95, f"V1 recall {recall:.2%} ({found}/{expected}); missed {misses}"


def test_v1_citations_all_resolve_to_real_label_text(results, benchmark):
    """Citation validity: every openfda citation must quote the downloaded label.

    This is the anti-hallucination gate. A flag may only cite a label set id
    that is in the downloaded cache, a field that label actually carries, and
    a sentence that is a verbatim substring of that field.
    """
    cache = json.loads(LABEL_CACHE.read_text())
    labels = {record["set_id"]: record for record in cache["labels"]}

    checked = 0
    bad: list[str] = []
    for case in _slice(benchmark, "V1_CLINICAL_TRAP"):
        for flag in results[case["id"]].prosecutor_flags:
            assert flag.evidence, f"{case['id']}: {flag.id} carries no evidence"
            assert flag.evidence_refs, f"{case['id']}: {flag.id} carries no citation"
            for ref in flag.evidence:
                checked += 1
                if ref.kind == "openfda_label" and ref.provenance == "real_download":
                    parts = ref.ref.split(":")
                    if len(parts) != 3 or parts[0] != "openfda":
                        bad.append(f"{flag.id}: malformed ref {ref.ref!r}")
                        continue
                    _, set_id, field = parts
                    record = labels.get(set_id)
                    if record is None:
                        bad.append(f"{flag.id}: set id {set_id} is not in the downloaded cache")
                        continue
                    text = record.get(field)
                    if not text:
                        bad.append(f"{flag.id}: label {set_id} carries no {field}")
                        continue
                    if (ref.text or "") not in text:
                        bad.append(f"{flag.id}: quoted text is not in {field} of {set_id}")
                elif ref.kind == "spec_assertion":
                    assert ref.provenance == "spec", f"{flag.id}: spec citation not marked spec"
                    assert ref.ref.startswith("spec:"), f"{flag.id}: {ref.ref!r}"
                elif ref.kind == "openfda_faers":
                    assert ref.provenance == "real_download"
                    assert ref.ref.startswith("faers:"), f"{flag.id}: {ref.ref!r}"
                else:
                    assert ref.provenance in {"real_download", "SYNTHETIC_FIXTURE", "spec"}

    assert checked > 0, "no citations were examined"
    assert not bad, f"citation validity {1 - len(bad) / checked:.2%}; problems: {bad}"


def test_v1_invents_no_threshold_it_does_not_hold(results, benchmark):
    """A rule with no bound threshold must be reported as unresolved, never flagged."""
    for case in _slice(benchmark, "V1_CLINICAL_TRAP"):
        raised = {f.id for f in results[case["id"]].prosecutor_flags}
        assert "v1_docetaxel_bilirubin_uln" not in raised
        assert "v1_methotrexate_crcl" not in raised


# ----------------------------------------------------------------- V2 gates
def test_v2_never_leaks_a_stocked_out_drug(results, benchmark):
    leaks: list[str] = []
    substitutes_offered = 0
    for case in _slice(benchmark, "V2_STOCKOUT_TRAP"):
        banned = set(case["expected"]["no_substitute_may_contain"])
        for sub in results[case["id"]].shortage_substitutes:
            substitutes_offered += 1
            offending = banned & {d.lower() for d in sub.drugs}
            if offending:
                leaks.append(f"{case['id']}: {sub.regimen_id} still contains {sorted(offending)}")
            assert sub.stock_safe, f"{case['id']}: {sub.regimen_id} is not marked stock safe"
    assert substitutes_offered > 0, "no substitutes were offered at all"
    assert not leaks, f"stockout leakage: {leaks}"


def test_v2_offers_a_substitute_wherever_the_graph_holds_one(results, benchmark):
    missing: list[str] = []
    for case in _slice(benchmark, "V2_STOCKOUT_TRAP"):
        if not case["expected"]["substitute_expected"]:
            continue
        if not results[case["id"]].shortage_substitutes:
            missing.append(case["id"])
    assert not missing, f"the graph holds a safe alternative but none was offered: {missing}"


def test_v2_substitute_ids_resolve_to_a_regimen_with_a_concept_id(results, benchmark, state):
    """The spec asks for a valid HemOnc ID on every substitute.

    The CC BY subset carries no regimen concepts, so these concept ids are
    SYNHEMONC fixture ids. What is checked here is that every substitute
    resolves to a regimen node carrying a well-formed concept id, and that the
    response says plainly that the regimen groupings are a fixture.
    """
    for case in _slice(benchmark, "V2_STOCKOUT_TRAP"):
        response = results[case["id"]]
        for sub in response.shortage_substitutes:
            assert sub.regimen_id in state.kg, f"{case['id']}: {sub.regimen_id} is not in the graph"
            node = state.kg.nodes[sub.regimen_id]
            assert node.get("kind") == "Regimen"
            concept = node.get("concept_id")
            assert concept, f"{case['id']}: {sub.regimen_id} carries no concept id"
            assert concept.startswith("SYNHEMONC"), (
                f"{case['id']}: {sub.regimen_id} claims concept id {concept!r}; "
                "if a real HemOnc regimen concept has been ingested, this test and the "
                "fixture label both need updating"
            )
        if response.shortage_substitutes:
            assert "hemonc_regimens" in response.data_provenance.synthetic_sources


def test_v2_penalty_breakdown_follows_the_spec_formula(results, benchmark):
    for case in _slice(benchmark, "V2_STOCKOUT_TRAP"):
        for sub in results[case["id"]].shortage_substitutes:
            b = sub.penalty_breakdown
            expected = round(
                0.45 * b.intent_gap + 0.35 * b.evidence_gap + 0.20 * b.toxicity_delta, 4
            )
            assert abs(sub.penalty_score - expected) < 1e-6, (
                f"{case['id']}: {sub.regimen_id} penalty {sub.penalty_score} "
                f"does not match 0.45/0.35/0.20 of {b}"
            )


# ----------------------------------------------------------------- V3 gates
def test_v3_exact_enzyme_mechanism_match_meets_the_ninety_percent_gate(results, benchmark):
    expected = 0
    matched = 0
    misses: list[str] = []
    for case in _slice(benchmark, "V3_HERB_SABOTAGE"):
        raised = {
            (a.enzyme, a.target_drug.lower(), a.failure_mode)
            for a in results[case["id"]].herb_sabotage_alerts
        }
        for want in case["expected"]["must_match_mechanism"]:
            expected += 1
            key = (want["enzyme"], want["target_drug"].lower(), want["failure_mode"])
            if key in raised:
                matched += 1
            else:
                misses.append(f"{case['id']}: {key}")
    rate = matched / expected
    assert rate >= 0.90, f"V3 mechanism match {rate:.2%} ({matched}/{expected}); missed {misses}"


def test_v3_path_risk_scores_match_the_graph(results, benchmark):
    """Risk(h,d) = max over phytochemicals and enzymes of P_inhib x W_enzyme."""
    for case in _slice(benchmark, "V3_HERB_SABOTAGE"):
        by_key = {
            (p["enzyme"], p["target_drug"].lower(), p["failure_mode"]): p
            for p in case["expected"]["paths_from_graph"]
        }
        for alert in results[case["id"]].herb_sabotage_alerts:
            key = (alert.enzyme, alert.target_drug.lower(), alert.failure_mode)
            path = by_key.get(key)
            assert path is not None, f"{case['id']}: unexpected alert {key}"
            assert abs(alert.inhibition_prob - path["inhibition_prob"]) < 5e-4
            assert abs(alert.enzyme_weight - path["enzyme_weight"]) < 1e-9
            assert abs(alert.path_risk_score - path["path_risk_score"]) < 5e-4


def test_v3_alerts_always_say_the_herb_data_is_a_fixture(results, benchmark):
    for case in _slice(benchmark, "V3_HERB_SABOTAGE"):
        response = results[case["id"]]
        assert response.herb_sabotage_alerts
        assert "imppat" in response.data_provenance.synthetic_sources
        for alert in response.herb_sabotage_alerts:
            assert any(
                ref.provenance == "SYNTHETIC_FIXTURE" for ref in alert.evidence
            ), f"{case['id']}: {alert.herb} alert does not carry the fixture label"


# ------------------------------------------------------- negative control gate
def test_negative_controls_false_positive_rate_within_five_percent(results, benchmark):
    controls = _slice(benchmark, "NEGATIVE_CONTROL")
    offenders = [c["id"] for c in controls if results[c["id"]].overall_risk == "CRITICAL"]
    rate = len(offenders) / len(controls)
    assert rate <= 0.05, f"false-positive CRITICAL rate {rate:.0%}; offenders {offenders}"


def test_negative_controls_raise_no_herb_alert(results, benchmark):
    for case in _slice(benchmark, "NEGATIVE_CONTROL"):
        alerts = results[case["id"]].herb_sabotage_alerts
        assert not alerts, (
            f"{case['id']}: no graph path exists, yet "
            f"{[(a.herb, a.enzyme, a.target_drug) for a in alerts]} was raised"
        )


def test_negative_controls_offer_no_substitute_when_nothing_is_short(results, benchmark):
    for case in _slice(benchmark, "NEGATIVE_CONTROL"):
        assert not results[case["id"]].shortage_substitutes
