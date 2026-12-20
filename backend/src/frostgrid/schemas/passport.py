"""Validated schemas for FrostGrid's transparent Energy Resilience Passport."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from frostgrid.schemas.common import ProvenanceMeta

ResilienceGrade = Literal["A", "B", "C", "D", "F"]

PASSPORT_CERTIFICATION_NOTICE: str = (
    "PROTOTYPE DECISION-SUPPORT ASSESSMENT ONLY: This Energy Resilience Passport is derived "
    "from synthetic simulation models. It is NOT a certified electrical safety inspection, "
    "grid compliance certificate, or physical microgrid protection sign-off."
)


class DimensionScore(BaseModel):
    """One transparent, formula-backed resilience assessment dimension."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    dimension_id: str
    name: str
    weight: float = Field(gt=0.0, le=1.0)
    score: float = Field(ge=0.0, le=100.0)
    weighted_contribution: float = Field(ge=0.0, le=100.0)
    source_scenarios: str
    formula: str
    inputs_summary: str
    limitation: str
    status: Literal["STRONG", "ADEQUATE", "WEAK", "CRITICAL"]


class PassportRecommendation(BaseModel):
    """Actionable engineering recommendation tied to a specific weak dimension."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    priority: Literal["HIGH", "MEDIUM", "LOW"]
    dimension_id: str
    dimension_name: str
    current_score: float = Field(ge=0.0, le=100.0)
    recommendation: str
    expected_impact: str


class ConfigurationAssessment(BaseModel):
    """Full 8-dimension resilience assessment for one festival configuration."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: Literal["BASELINE", "IMPROVED"]
    config_name: str
    config_hash: str
    generator_rated_kw: float
    battery_capacity_kwh: float
    battery_max_power_kw: float
    battery_init_soc_fraction: float
    solar_nameplate_kwp: float

    overall_score: float = Field(ge=0.0, le=100.0)
    grade: ResilienceGrade
    dimensions: tuple[DimensionScore, ...]
    recommendations: tuple[PassportRecommendation, ...]

    # Key underlying metrics reported cleanly for auditability
    generator_failure_critical_cov_rb: float = Field(ge=0.0, le=1.0)
    generator_failure_critical_cov_lp: float = Field(ge=0.0, le=1.0)
    generator_failure_unserved_rb_kwh: float = Field(ge=0.0)
    compound_unserved_rb_kwh: float = Field(ge=0.0)
    compound_unserved_lp_kwh: float = Field(ge=0.0)
    cold_wave_flex_curt_kwh: float = Field(ge=0.0)
    battery_autonomy_hours: float = Field(ge=0.0)

    @model_validator(mode="after")
    def check_weights_and_score(self) -> "ConfigurationAssessment":
        weight_sum = sum(d.weight for d in self.dimensions)
        if abs(weight_sum - 1.0) > 1e-6:
            raise ValueError(f"Dimension weights must sum to 1.0, got {weight_sum:.6f}.")
        recomputed = sum(d.score * d.weight for d in self.dimensions)
        if abs(recomputed - self.overall_score) > 0.05:
            raise ValueError(
                f"overall_score ({self.overall_score:.3f}) does not match weighted sum "
                f"({recomputed:.3f})."
            )
        return self


class ResilienceUpgradeChange(BaseModel):
    """Explicit engineering parameter difference between Baseline and Improved config."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    parameter: str
    baseline_value: str
    improved_value: str
    engineering_rationale: str


class ResiliencePassport(BaseModel):
    """Complete Energy Resilience Passport comparing Baseline vs Improved configuration."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    passport_id: str
    festival_id: str
    festival_name: str
    certification_notice: str = PASSPORT_CERTIFICATION_NOTICE
    methodology_summary: str
    baseline_config_isolated: bool

    baseline: ConfigurationAssessment
    improved: ConfigurationAssessment
    score_delta: float
    upgrade_changes: tuple[ResilienceUpgradeChange, ...]
    dimension_deltas: dict[str, float]
    executive_summary: str
    provenance: ProvenanceMeta
