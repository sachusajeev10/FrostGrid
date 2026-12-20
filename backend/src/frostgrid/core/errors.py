"""Domain exception hierarchy for clean separation from HTTP error handling."""

from typing import Any


class FrostGridError(Exception):
    """Base exception for all FrostGrid domain errors."""

    error_code: str = "FROSTGRID_ERROR"

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ConfigurationError(FrostGridError):
    """Raised when festival configuration violates structural or physical constraints."""

    error_code = "CONFIGURATION_ERROR"


class PowerBalanceError(FrostGridError):
    """Raised when single-bus power balance residual exceeds numerical tolerance."""

    error_code = "POWER_BALANCE_ERROR"


class InfeasibleDispatchError(FrostGridError):
    """Raised when the optimisation solver fails to find a feasible dispatch."""

    error_code = "INFEASIBLE_DISPATCH_ERROR"


class ScenarioConfigError(FrostGridError):
    """Raised when a scenario modifier references invalid assets, loads, or steps."""

    error_code = "SCENARIO_CONFIG_ERROR"
