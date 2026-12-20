"""FastAPI application factory for FrostGrid."""

import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from frostgrid import __version__
from frostgrid.api.v1.router import api_v1_router
from frostgrid.core.errors import FrostGridError, InfeasibleDispatchError
from frostgrid.schemas.common import ErrorResponse

_DEFAULT_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]


def _get_allowed_origins() -> list[str]:
    env_origins = os.getenv("ALLOWED_ORIGINS", "")
    parsed = [o.strip() for o in env_origins.split(",") if o.strip()]
    return list(dict.fromkeys([*parsed, *_DEFAULT_ORIGINS]))


def create_app() -> FastAPI:
    """Create and configure the FrostGrid FastAPI application."""
    app = FastAPI(
        title="FrostGrid API",
        description="The Winter Festival Energy Resilience Twin — decision-support simulation API",
        version=__version__,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=_get_allowed_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.exception_handler(InfeasibleDispatchError)
    async def handle_infeasible_error(
        _request: Request, exc: InfeasibleDispatchError
    ) -> JSONResponse:
        payload = ErrorResponse(
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )
        return JSONResponse(status_code=409, content=payload.model_dump())

    @app.exception_handler(FrostGridError)
    async def handle_domain_error(_request: Request, exc: FrostGridError) -> JSONResponse:
        payload = ErrorResponse(
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )
        return JSONResponse(status_code=400, content=payload.model_dump())

    @app.exception_handler(ValueError)
    async def handle_value_error(_request: Request, exc: ValueError) -> JSONResponse:
        payload = ErrorResponse(error_code="VALIDATION_ERROR", message=str(exc))
        return JSONResponse(status_code=422, content=payload.model_dump())

    app.include_router(api_v1_router)
    return app


app = create_app()
