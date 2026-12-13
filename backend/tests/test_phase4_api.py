"""Phase 4 acceptance tests: the /api/v1 surface and the OpenAPI contract.

The spec's acceptance criteria for this phase are that /openapi.json validates
with zero untyped dict responses, that CORS allows http://localhost:3000, and
that an end-to-end analyze call finishes in under four seconds once the graph is
loaded. Each of those gets a test here. The LLM verifier is switched off in the
latency test, because a network call to Gemini is not part of the engine's own
cost and no key is configured in CI.
"""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def sample_request():
    return {
        "patient": {
            "age": 61,
            "sex": "M",
            "cancer_condition_id": "cond:gastric_ca",
            "treatment_line": "1L",
            "labs": {"crcl_ml_min": 52.0, "bilirubin_mg_dl": 0.9, "anc_k_ul": 1.2},
            "biomarkers_tested": [],
            "comorbidities": [],
            "concurrent_meds": ["warfarin"],
        },
        "proposed_regimen_id": "reg:dcf_gastric",
        "stockout_drugs": ["cisplatin"],
        "patient_herbs": ["Piper nigrum"],
    }


# ----------------------------------------------------------------- contract
def test_openapi_has_no_untyped_dict_responses(client):
    schema = client.get("/openapi.json").json()
    untyped = []
    for path, methods in schema["paths"].items():
        for method, op in methods.items():
            for code, response in op.get("responses", {}).items():
                content = response.get("content", {})
                body = content.get("application/json", {})
                if not content:
                    continue  # 204 and friends carry no body
                media = body.get("schema")
                if media is None:
                    untyped.append(f"{method.upper()} {path} {code}: no schema")
                    continue
                if media == {"type": "object"} or media == {}:
                    untyped.append(f"{method.upper()} {path} {code}: untyped object")
    assert untyped == [], untyped


def test_every_route_in_the_spec_is_mounted(client):
    paths = set(client.get("/openapi.json").json()["paths"])
    for route in (
        "/api/v1/redteam/analyze",
        "/api/v1/catalog/herbs",
        "/api/v1/catalog/regimens",
        "/health",
    ):
        assert route in paths, f"{route} is missing from the OpenAPI schema"


def test_cors_allows_the_dashboard_origin(client):
    response = client.options(
        "/api/v1/redteam/analyze",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert (
        response.headers["access-control-allow-origin"] == "http://localhost:3000"
    )


def test_health_reports_a_loaded_graph(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["kg_nodes"] > 0 and body["kg_edges"] > 0
    assert set(body["cyp450_models"]) == {
        "CYP3A4",
        "CYP2D6",
        "CYP2C9",
        "CYP2C19",
        "CYP1A2",
    }
    assert body["load_errors"] == []
    # The provenance of every source rides through to the health probe, so a
    # fixture can never be mistaken for a real download from the API alone.
    assert body["data_provenance"]["imppat"] == "SYNTHETIC_FIXTURE"
    assert body["data_provenance"]["openfda"] == "real_download"


# ------------------------------------------------------------------ analyze
def test_analyze_returns_all_three_vectors(client, sample_request):
    response = client.post("/api/v1/redteam/analyze", json=sample_request)
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["overall_risk"] == "CRITICAL"
    assert body["prosecutor_flags"], "V1 produced no flags for ANC 1.2 on docetaxel"
    assert body["shortage_substitutes"], "V2 produced no substitute for a cisplatin stockout"
    assert body["herb_sabotage_alerts"], "V3 produced no alert for black pepper"
    assert body["sabotage_subgraph"]["nodes"], "the React Flow subgraph is empty"
    assert body["request_echo"]["proposed_regimen_id"] == "reg:dcf_gastric"
    assert (
        body["disclaimer"]
        == "Decision-Support Research Prototype - Clinician Verification Required"
    )
    assert body["elapsed_ms"] >= 0


def test_analyze_labels_its_fixture_sources(client, sample_request):
    body = client.post("/api/v1/redteam/analyze", json=sample_request).json()
    notice = body["data_provenance"]
    assert "imppat" in notice["synthetic_sources"]
    assert notice["warning"], "a response carrying fixture data has no warning"
    # Every herb alert cites IMPPAT, which is a fixture here, so each alert must
    # carry that provenance on at least one of its evidence rows.
    for alert in body["herb_sabotage_alerts"]:
        provenances = {ref["provenance"] for ref in alert["evidence"]}
        assert "SYNTHETIC_FIXTURE" in provenances


def test_analyze_rejects_an_unknown_regimen(client, sample_request):
    payload = {**sample_request, "proposed_regimen_id": "reg:not_a_regimen"}
    response = client.post("/api/v1/redteam/analyze", json=payload)
    assert response.status_code == 404
    assert "catalog/regimens" in response.json()["detail"]


def test_analyze_rejects_an_unknown_condition(client, sample_request):
    patient = {**sample_request["patient"], "cancer_condition_id": "cond:nope"}
    response = client.post(
        "/api/v1/redteam/analyze", json={**sample_request, "patient": patient}
    )
    assert response.status_code == 404


def test_analyze_rejects_an_unknown_field(client, sample_request):
    # extra="forbid" on every contract means a typo in the dashboard fails loudly
    # rather than being silently dropped.
    response = client.post(
        "/api/v1/redteam/analyze", json={**sample_request, "stockout_drug": ["cisplatin"]}
    )
    assert response.status_code == 422


def test_analyze_latency_is_under_four_seconds(client, sample_request):
    # Warm the graph and the DuckDB connection first; the criterion excludes cold start.
    client.post("/api/v1/redteam/analyze", json=sample_request)
    started = time.perf_counter()
    response = client.post("/api/v1/redteam/analyze", json=sample_request)
    elapsed = time.perf_counter() - started
    assert response.status_code == 200
    assert elapsed < 4.0, f"analyze took {elapsed:.2f}s"


# ------------------------------------------------------------------ catalog
def test_herb_catalog_matches_a_common_name(client):
    body = client.get("/api/v1/catalog/herbs", params={"q": "kali mirch"}).json()
    assert [h["botanical_name"] for h in body] == ["Piper nigrum"]
    assert body[0]["phytochemical_count"] >= 1
    assert body[0]["provenance"] == "SYNTHETIC_FIXTURE"


def test_herb_catalog_prefers_a_prefix_match(client):
    body = client.get("/api/v1/catalog/herbs", params={"q": "cur"}).json()
    assert body, "no herb matched 'cur'"
    assert body[0]["botanical_name"].lower().startswith("cur")


def test_herb_catalog_returns_everything_for_an_empty_query(client):
    body = client.get("/api/v1/catalog/herbs", params={"limit": 200}).json()
    assert len(body) == 16


def test_regimen_catalog_filters_by_condition(client):
    body = client.get(
        "/api/v1/catalog/regimens", params={"condition": "cond:gastric_ca"}
    ).json()
    assert [c["condition_id"] for c in body["conditions"]] == ["cond:gastric_ca"]
    assert body["regimens"], "the gastric condition has no regimens"
    assert {r["condition_id"] for r in body["regimens"]} == {"cond:gastric_ca"}
    assert body["conditions"][0]["regimen_count"] == len(body["regimens"])
    dcf = next(r for r in body["regimens"] if r["regimen_id"] == "reg:dcf_gastric")
    assert set(dcf["drugs"]) == {"docetaxel", "cisplatin", "fluorouracil"}


def test_regimen_catalog_says_its_regimens_are_fixtures(client):
    body = client.get("/api/v1/catalog/regimens").json()
    assert len(body["conditions"]) == 13
    assert len(body["regimens"]) == 50
    assert body["drugs"], "the catalogue lists no component drugs"
    # The HemOnc CC BY subset carries no regimen concepts, so every regimen
    # grouping and study count here is still a labelled fixture. The dashboard
    # reads this field, so it has to keep saying so.
    assert all(r["provenance"] == "SYNTHETIC_FIXTURE" for r in body["regimens"])
    assert body["provenance"].startswith("SYNTHETIC_FIXTURE")


def test_regimen_catalog_rejects_an_unknown_condition(client):
    assert (
        client.get("/api/v1/catalog/regimens", params={"condition": "cond:nope"}).status_code
        == 404
    )
