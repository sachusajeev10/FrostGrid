"""Integration tests for FrostGrid FastAPI /api/v1 endpoints."""

from fastapi.testclient import TestClient

from frostgrid.main import create_app

client = TestClient(create_app())


def test_health_endpoint() -> None:
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert "not a certified electrical safety system" in body["disclaimer"]


def test_default_festival_endpoint() -> None:
    res = client.get("/api/v1/festival/default")
    assert res.status_code == 200
    body = res.json()
    assert len(body["zones"]) == 5
    assert len(body["loads"]) == 12
    assert len(body["asset_relationships"]) == 20
    assert body["provenance"]["is_synthetic"] is True


def test_baseline_simulation_endpoint_rule_based_and_lp() -> None:
    rb = client.post("/api/v1/simulations/baseline", json={"dispatch_mode": "RULE_BASED"})
    assert rb.status_code == 200
    rb_body = rb.json()
    assert len(rb_body["steps"]) == 96
    assert rb_body["dispatch_mode"] == "RULE_BASED"
    assert rb_body["kpis"]["max_abs_balance_residual_kw"] <= 1e-6

    lp = client.post("/api/v1/simulations/baseline", json={"dispatch_mode": "OPTIMISED_LP"})
    assert lp.status_code == 200
    lp_body = lp.json()
    assert len(lp_body["steps"]) == 96
    assert lp_body["dispatch_mode"] == "OPTIMISED_LP"
    assert lp_body["kpis"]["critical_service_fraction"] == 1.0


def test_optimise_endpoint() -> None:
    res = client.post(
        "/api/v1/optimise",
        json={"strict_critical_protection": False, "include_baseline_comparison": True},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "OPTIMAL"
    assert body["constraints_verified"] is True
    assert body["audit"]["all_passed"] is True
    assert body["comparison"] is not None
    assert body["simulation_result"] is not None


def test_scenarios_presets_and_run_endpoint() -> None:
    presets_res = client.get("/api/v1/scenarios/presets")
    assert presets_res.status_code == 200
    presets = presets_res.json()
    assert len(presets) == 6

    gen_failure = next(p for p in presets if p["scenario_id"] == "GENERATOR_FAILURE")
    run_res = client.post("/api/v1/scenarios/run", json=gen_failure)
    assert run_res.status_code == 200
    body = run_res.json()
    assert body["baseline_isolated"] is True
    assert body["recovered_status"] == "OPTIMAL"
    assert len(body["vulnerable_zones"]) == 5
    assert len(body["state_comparison"]) == 3
    assert len(body["recovery_timeline"]["events"]) > 0


def test_resilience_passport_endpoint() -> None:
    res = client.get("/api/v1/resilience/passport")
    assert res.status_code == 200
    body = res.json()
    assert body["baseline_config_isolated"] is True
    assert len(body["baseline"]["dimensions"]) == 8
    assert len(body["improved"]["dimensions"]) == 8
    assert body["improved"]["overall_score"] > body["baseline"]["overall_score"]
    assert "NOT a certified electrical safety" in body["certification_notice"]
