"""P1 report explainer: plain-language explanations of laboratory reports.

A module of the MedAI platform. It reads the report from the FHIR server,
asks a language model to phrase it for patients, and (from step 4 on)
writes the result back to FHIR. It has no database and no access to any
other component's internals.

The API is meant for the platform backend inside the Docker network (the
backend checks who may ask); it is not published to the outside.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.facts import ReportFacts, report_facts
from app.fhir import FhirClient, FhirError, NotFoundError
from app.llm import FakeModel, Model, ModelUnavailableError, OllamaModel

FhirId = Annotated[str, Field(pattern=r"^[A-Za-z0-9\-.]{1,64}$")]


class DraftRequest(BaseModel):
    patient_id: FhirId
    report_id: FhirId
    language: Literal["de"] = "de"


class FactOut(BaseModel):
    source: str
    loinc: str | None
    name: str
    value: float | None
    value_text: str | None
    unit: str | None


class DraftResponse(BaseModel):
    report: str
    model: str
    model_version: str
    facts: list[FactOut]
    text: str


def build_model(settings: Settings, http: httpx.AsyncClient) -> Model:
    if settings.provider == "fake":
        return FakeModel()
    return OllamaModel(settings.ollama_url, settings.model, http, settings.model_timeout_s)


def create_app(settings: Settings | None = None, model: Model | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient(timeout=30) as http:
            app.state.fhir = FhirClient(settings.fhir_base_url, http)
            app.state.model = model or build_model(settings, http)
            yield

    app = FastAPI(
        title="MedAI P1 Report Explainer",
        version="0.1.0",
        description="Research prototype with synthetic data. Not a medical device.",
        lifespan=lifespan,
    )

    @app.exception_handler(ModelUnavailableError)
    async def model_unavailable(_: Request, err: ModelUnavailableError) -> JSONResponse:
        return JSONResponse(
            status_code=503, content={"detail": f"Sprachmodell nicht verfügbar: {err}"}
        )

    @app.exception_handler(FhirError)
    async def fhir_error(_: Request, __: FhirError) -> JSONResponse:
        return JSONResponse(status_code=502, content={"detail": "FHIR server error"})

    @app.get("/health")
    async def health(request: Request) -> JSONResponse:
        """Up as long as the FHIR server answers; the model status is reported,
        not required (it may still be downloading)."""
        fhir_up = await request.app.state.fhir.ping()
        try:
            info = await request.app.state.model.info()
            model = {"status": "ready", "name": info.name, "version": info.version}
        except ModelUnavailableError as err:
            model = {"status": "unavailable", "detail": str(err)}
        return JSONResponse(
            status_code=200 if fhir_up else 503,
            content={"fhir": "up" if fhir_up else "down", "model": model},
        )

    @app.post("/v1/drafts", response_model=DraftResponse)
    async def draft(request: Request, body: DraftRequest) -> DraftResponse:
        """A first plain-language draft for one laboratory report (no
        guardrails yet, nothing stored)."""
        facts = await load_facts(request.app.state.fhir, body.patient_id, body.report_id)
        model: Model = request.app.state.model
        info = await model.info()
        text = await model.generate(DRAFT_SYSTEM, draft_prompt(facts))
        return DraftResponse(
            report=facts.report,
            model=info.name,
            model_version=info.version,
            facts=[FactOut(**fact.__dict__) for fact in facts.facts],
            text=text.strip(),
        )

    return app


async def load_facts(fhir: FhirClient, patient_id: str, report_id: str) -> ReportFacts:
    try:
        report, results = await fhir.report_with_results(report_id)
    except NotFoundError as err:
        raise HTTPException(404, "Befund nicht gefunden") from err
    if (report.get("subject") or {}).get("reference") != f"Patient/{patient_id}":
        # Same answer as for a missing report: reveal nothing about other patients.
        raise HTTPException(404, "Befund nicht gefunden")
    return report_facts(report, results)


DRAFT_SYSTEM = (
    "Du erklärst Laborbefunde für Patientinnen und Patienten in einfacher deutscher "
    "Sprache, kurze Sätze, ohne Fachbegriffe. Du stellst keine Diagnosen und gibst "
    "keine Behandlungs- oder Medikamentenempfehlungen."
)


def draft_prompt(facts: ReportFacts) -> str:
    lines = [f"Befund: {facts.title}"]
    for fact in facts.facts:
        value = (
            f"{fact.value:g} {fact.unit or ''}".strip()
            if fact.value is not None
            else (fact.value_text or "kein Wert")
        )
        lines.append(f"- {fact.name}: {value}")
    lines.append("Erkläre in 3 bis 5 Sätzen, was in diesem Befund gemessen wurde.")
    return "\n".join(lines)


app = create_app()
