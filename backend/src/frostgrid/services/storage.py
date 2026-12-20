"""Storage and alerting port with local InMemory and AWS (DynamoDB/S3/SNS) adapters.

DynamoDB stores compact queryable metadata (< 4 KB/item) and S3 pointers.
S3 stores full 96-step JSON payloads with encryption and lifecycle expiry.
"""

from __future__ import annotations

import json
import os
import time
from decimal import Decimal
from typing import Any, Protocol


def _to_decimal(value: float) -> Decimal:
    """Convert float to DynamoDB-compatible Decimal with bounded precision."""
    return Decimal(str(round(float(value), 4)))

from frostgrid.schemas.passport import ResiliencePassport
from frostgrid.schemas.scenario import ScenarioRunResult


class RunStore(Protocol):
    """Port for persisting simulation artifacts and publishing resilience alerts."""

    def save_scenario_run(self, result: ScenarioRunResult, job_id: str) -> dict[str, Any]: ...

    def save_passport(self, passport: ResiliencePassport, job_id: str) -> dict[str, Any]: ...

    def publish_alert(self, subject: str, message: str) -> None: ...


class InMemoryRunStore:
    """Local test & development adapter requiring zero AWS credentials."""

    def __init__(self) -> None:
        self.records: dict[str, dict[str, Any]] = {}
        self.objects: dict[str, str] = {}
        self.alerts: list[dict[str, str]] = []

    def save_scenario_run(self, result: ScenarioRunResult, job_id: str) -> dict[str, Any]:
        s3_key = f"scenarios/{job_id}/result.json"
        self.objects[s3_key] = result.model_dump_json()
        item = {
            "pk": f"RUN#{job_id}",
            "sk": "META",
            "festival_id": result.baseline_simulation.festival_id,
            "scenario_id": result.scenario.scenario_id,
            "baseline_isolated": result.baseline_isolated,
            "recovered_status": result.recovered_status,
            "critical_unserved_disrupted_kwh": result.disrupted_simulation.kpis.critical_unserved_kwh,
            "critical_unserved_recovered_kwh": result.recovered_simulation.kpis.critical_unserved_kwh,
            "s3_key": s3_key,
            "created_at_epoch": int(time.time()),
        }
        self.records[item["pk"]] = item
        return item

    def save_passport(self, passport: ResiliencePassport, job_id: str) -> dict[str, Any]:
        s3_key = f"passports/{passport.passport_id}.json"
        self.objects[s3_key] = passport.model_dump_json()
        item = {
            "pk": f"PASSPORT#{passport.passport_id}",
            "sk": "SUMMARY",
            "job_id": job_id,
            "festival_id": passport.festival_id,
            "baseline_score": passport.baseline.overall_score,
            "baseline_grade": passport.baseline.grade,
            "improved_score": passport.improved.overall_score,
            "score_delta": passport.score_delta,
            "s3_key": s3_key,
            "created_at_epoch": int(time.time()),
        }
        self.records[item["pk"]] = item
        return item

    def publish_alert(self, subject: str, message: str) -> None:
        self.alerts.append({"subject": subject, "message": message})


class AwsRunStore:
    """Production serverless adapter backed by DynamoDB, S3, and SNS."""

    def __init__(
        self,
        table_name: str,
        bucket_name: str,
        alerts_topic_arn: str | None = None,
        ttl_days: int = 30,
    ) -> None:
        import boto3

        self.table_name = table_name
        self.bucket_name = bucket_name
        self.alerts_topic_arn = alerts_topic_arn
        self.ttl_days = ttl_days
        self._dynamodb = boto3.resource("dynamodb").Table(table_name)
        self._s3 = boto3.client("s3")
        self._sns = boto3.client("sns") if alerts_topic_arn else None

    def _put_json_object(self, key: str, body: str) -> None:
        self._s3.put_object(
            Bucket=self.bucket_name,
            Key=key,
            Body=body.encode("utf-8"),
            ContentType="application/json",
            ServerSideEncryption="AES256",
        )

    def save_scenario_run(self, result: ScenarioRunResult, job_id: str) -> dict[str, Any]:
        s3_key = f"scenarios/{job_id}/result.json"
        self._put_json_object(s3_key, result.model_dump_json())
        now = int(time.time())
        item = {
            "pk": f"RUN#{job_id}",
            "sk": "META",
            "gsi1_pk": f"FESTIVAL#{result.baseline_simulation.festival_id}",
            "gsi1_sk": f"{now}#RUN#{job_id}",
            "scenario_id": result.scenario.scenario_id,
            "baseline_isolated": result.baseline_isolated,
            "recovered_status": result.recovered_status,
            "critical_unserved_disrupted_kwh": _to_decimal(
                result.disrupted_simulation.kpis.critical_unserved_kwh
            ),
            "critical_unserved_recovered_kwh": _to_decimal(
                result.recovered_simulation.kpis.critical_unserved_kwh
            ),
            "s3_key": s3_key,
            "created_at_epoch": now,
            "expires_at": now + self.ttl_days * 86400,
        }
        self._dynamodb.put_item(Item=item)
        return item

    def save_passport(self, passport: ResiliencePassport, job_id: str) -> dict[str, Any]:
        s3_key = f"passports/{passport.passport_id}.json"
        self._put_json_object(s3_key, passport.model_dump_json())
        now = int(time.time())
        item = {
            "pk": f"PASSPORT#{passport.passport_id}",
            "sk": "SUMMARY",
            "gsi1_pk": f"FESTIVAL#{passport.festival_id}",
            "gsi1_sk": f"{now}#PASSPORT#{passport.passport_id}",
            "job_id": job_id,
            "baseline_score": _to_decimal(passport.baseline.overall_score),
            "baseline_grade": passport.baseline.grade,
            "improved_score": _to_decimal(passport.improved.overall_score),
            "score_delta": _to_decimal(passport.score_delta),
            "s3_key": s3_key,
            "created_at_epoch": now,
            "expires_at": now + self.ttl_days * 86400,
        }
        self._dynamodb.put_item(Item=item)
        return item

    def publish_alert(self, subject: str, message: str) -> None:
        if not self._sns or not self.alerts_topic_arn:
            return
        self._sns.publish(
            TopicArn=self.alerts_topic_arn,
            Subject=subject[:100],
            Message=json.dumps({"source": "frostgrid", "subject": subject, "message": message}),
        )


def create_default_run_store() -> RunStore:
    """Instantiate AwsRunStore when cloud env vars are present, else InMemoryRunStore."""
    table_name = os.getenv("DYNAMODB_TABLE_NAME")
    bucket_name = os.getenv("ARTIFACTS_BUCKET_NAME")
    if table_name and bucket_name:
        return AwsRunStore(
            table_name=table_name,
            bucket_name=bucket_name,
            alerts_topic_arn=os.getenv("ALERTS_TOPIC_ARN"),
        )
    return InMemoryRunStore()
