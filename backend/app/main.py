"""FastAPI application: a thin, typed layer over the FHIR R4 API."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import Settings, get_settings
from app.fhir_client import FhirClient, FhirError, FhirNotFoundError, FhirUnavailableError
from app.routers import patients

DISCLAIMER = "Research prototype with synthetic data. Not a medical device, not for diagnosis."


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # One shared HTTP client for the app's lifetime: reuses connections.
        async with httpx.AsyncClient(timeout=settings.fhir_timeout_s) as http:
            app.state.fhir = FhirClient(settings.fhir_base_url, http)
            yield

    app = FastAPI(
        title="MedAI Platform API",
        version="0.1.0",
        description=DISCLAIMER,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET"],
        allow_headers=["*"],
    )
    app.include_router(patients.router)

    @app.exception_handler(FhirNotFoundError)
    async def not_found(_: Request, __: FhirNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": "Not found"})

    @app.exception_handler(FhirUnavailableError)
    async def unavailable(_: Request, __: FhirUnavailableError) -> JSONResponse:
        return JSONResponse(status_code=502, content={"detail": "FHIR server unreachable"})

    @app.exception_handler(FhirError)
    async def fhir_error(_: Request, __: FhirError) -> JSONResponse:
        return JSONResponse(status_code=502, content={"detail": "FHIR server error"})

    @app.get("/health", tags=["meta"])
    async def health(request: Request) -> JSONResponse:
        if await request.app.state.fhir.ping():
            return JSONResponse(status_code=200, content={"status": "ok", "fhir": "up"})
        return JSONResponse(status_code=503, content={"status": "degraded", "fhir": "down"})

    return app


app = create_app()
