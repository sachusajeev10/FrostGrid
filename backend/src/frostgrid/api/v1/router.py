"""Root /api/v1 router assembling all FrostGrid domain routes."""

from fastapi import APIRouter

from frostgrid import __version__
from frostgrid.api.v1 import festival, optimisation, resilience, scenarios, simulations
from frostgrid.core.constants import SYNTHETIC_DISCLAIMER

api_v1_router = APIRouter(prefix="/api/v1")


@api_v1_router.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Return service health, version, and prototype disclaimer."""
    return {
        "status": "ok",
        "service": "frostgrid-api",
        "version": __version__,
        "disclaimer": SYNTHETIC_DISCLAIMER,
    }


api_v1_router.include_router(festival.router)
api_v1_router.include_router(simulations.router)
api_v1_router.include_router(optimisation.router)
api_v1_router.include_router(scenarios.router)
api_v1_router.include_router(resilience.router)
