"""Common metadata, provenance, and error envelope schemas."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from frostgrid.core.constants import SCHEMA_VERSION, SYNTHETIC_DISCLAIMER
from frostgrid.core.enums import DataProvenance


class ProvenanceMeta(BaseModel):
    """Explicit data-origin and disclaimer metadata attached to configs and outputs."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    classification: DataProvenance
    is_synthetic: bool = Field(
        description="True when derived from synthetic assumptions rather than measured data."
    )
    source_note: str = Field(min_length=1, description="Human-readable origin explanation.")
    schema_version: str = Field(default=SCHEMA_VERSION)
    disclaimer: str = Field(default=SYNTHETIC_DISCLAIMER)
    input_hash: str | None = Field(
        default=None,
        description="SHA-256 hash of canonical input configuration for determinism checks.",
    )


class ErrorResponse(BaseModel):
    """Standardised API error payload."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    error_code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
