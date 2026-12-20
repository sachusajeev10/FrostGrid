"""Local unit tests for AWS storage port and EventBridge async Lambda handler."""

import os

import pytest

from frostgrid.lambda_handler import async_job_handler
from frostgrid.services.storage import InMemoryRunStore


def test_async_job_handler_passport_and_threshold_alert(monkeypatch: pytest.MonkeyPatch) -> None:
    store = InMemoryRunStore()
    monkeypatch.setattr("frostgrid.lambda_handler.create_default_run_store", lambda: store)
    # Force threshold above expected baseline score (~85.3) to verify SNS alert path
    monkeypatch.setenv("ALERT_SCORE_THRESHOLD", "95.0")

    resp = async_job_handler(
        {
            "detail-type": "ResiliencePassportRequested",
            "detail": {"job_id": "test-passport-01"},
        },
        None,
    )

    assert resp["status"] == "COMPLETED"
    assert resp["job_id"] == "test-passport-01"
    assert len(store.records) == 1
    assert len(store.objects) == 1
    assert len(store.alerts) == 1
    assert "below threshold 95.0" in store.alerts[0]["message"]


def test_async_job_handler_scenario_run_persists_to_store(monkeypatch: pytest.MonkeyPatch) -> None:
    store = InMemoryRunStore()
    monkeypatch.setattr("frostgrid.lambda_handler.create_default_run_store", lambda: store)
    monkeypatch.delenv("DYNAMODB_TABLE_NAME", raising=False)
    monkeypatch.delenv("ARTIFACTS_BUCKET_NAME", raising=False)

    assert "DYNAMODB_TABLE_NAME" not in os.environ

    resp = async_job_handler(
        {
            "detail-type": "ScenarioRunRequested",
            "detail": {"job_id": "test-scenario-01", "scenario_id": "GENERATOR_FAILURE"},
        },
        None,
    )

    assert resp["status"] == "COMPLETED"
    record = resp["record"]
    assert record["scenario_id"] == "GENERATOR_FAILURE"
    assert record["baseline_isolated"] is True
    assert record["s3_key"] == "scenarios/test-scenario-01/result.json"
    assert record["s3_key"] in store.objects
