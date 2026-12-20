"""AWS Lambda entry points for FrostGrid HTTP API and asynchronous EventBridge jobs.

Optional cloud dependencies (`mangum`, `boto3`) are imported lazily inside the
Lambda entry points so local development and unit tests remain cloud-free.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from frostgrid.api.dependencies import get_default_festival_config
from frostgrid.engine.scenario import get_scenario_presets, run_scenario_analysis
from frostgrid.main import app
from frostgrid.schemas.scenario import ScenarioSpec
from frostgrid.services.resilience import generate_resilience_passport
from frostgrid.services.storage import create_default_run_store

logger = logging.getLogger("frostgrid.lambda")
logger.setLevel(os.getenv("LOG_LEVEL", "INFO"))

_mangum_handler: Any | None = None


def api_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """API Gateway HTTP API v2 -> FastAPI adapter powered by Mangum."""
    global _mangum_handler
    if _mangum_handler is None:
        from mangum import Mangum

        _mangum_handler = Mangum(app, lifespan="off")
    return _mangum_handler(event, context)


def async_job_handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    """EventBridge consumer executing long-running scenario or Passport assessments.

    Supported EventBridge detail types:
        - "ResiliencePassportRequested": generates full Passport & stores in S3/DynamoDB.
        - "ScenarioRunRequested": executes isolated ScenarioSpec & stores outputs.
    Also publishes an SNS alert when critical load is unserved or score < threshold.
    """
    detail_type = str(event.get("detail-type", "ResiliencePassportRequested"))
    detail = event.get("detail") or {}
    job_id = str(detail.get("job_id", "scheduled-job"))
    threshold = float(os.getenv("ALERT_SCORE_THRESHOLD", "75.0"))

    store = create_default_run_store()
    config = get_default_festival_config()

    logger.info(
        json.dumps(
            {
                "event": "async_job_started",
                "job_id": job_id,
                "detail_type": detail_type,
                "festival_id": config.festival_id,
            }
        )
    )

    if detail_type == "ScenarioRunRequested":
        preset_id = detail.get("scenario_id")
        if "spec" in detail:
            spec = ScenarioSpec.model_validate(detail["spec"])
        else:
            presets = {p.scenario_id: p for p in get_scenario_presets()}
            spec = presets.get(preset_id, presets["GENERATOR_FAILURE"])

        result = run_scenario_analysis(config, spec)
        record = store.save_scenario_run(result, job_id=job_id)
        crit_unserved = result.recovered_simulation.kpis.critical_unserved_kwh
        if crit_unserved > 1e-4:
            store.publish_alert(
                subject=f"[FrostGrid ALERT] Critical load unserved in {spec.scenario_id}",
                message=(
                    f"Job {job_id}: scenario {spec.scenario_id} reported "
                    f"{crit_unserved:.2f} kWh of unserved critical load even after LP recovery."
                ),
            )
        return {"status": "COMPLETED", "job_id": job_id, "record": record}

    # Default: full Resilience Passport assessment (e.g. scheduled pre-event check)
    passport = generate_resilience_passport(config)
    record = store.save_passport(passport, job_id=job_id)
    if passport.baseline.overall_score < threshold:
        store.publish_alert(
            subject=f"[FrostGrid ALERT] Baseline resilience score {passport.baseline.overall_score:.1f}",
            message=(
                f"Passport {passport.passport_id} scored {passport.baseline.overall_score:.1f}/100 "
                f"(Grade {passport.baseline.grade}), below threshold {threshold:.1f}. "
                f"Review recommended upgrade in FrostGrid."
            ),
        )
    logger.info(
        json.dumps(
            {
                "event": "async_job_completed",
                "job_id": job_id,
                "passport_id": passport.passport_id,
                "baseline_score": passport.baseline.overall_score,
            }
        )
    )
    return {"status": "COMPLETED", "job_id": job_id, "record": record}
