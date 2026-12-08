"""P1 report explainer: plain-language explanations of laboratory reports.

A module of the MedAI platform. It reads the report from the FHIR server,
lets a language model phrase it for patients under strict checks
(app.explain), and (from step 4 on) writes the result back to FHIR. It has
no database and no access to any other component's internals.

The API is meant for the platform backend inside the Docker network (the
backend checks who may ask); it is not published to the outside.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated, Literal

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.explain import ExplanationRejectedError, explain, panel_title
from app.facts import FLAG_TEXT, ReportFacts, Sex, reference_table, report_facts
from app.fhir import FhirClient, FhirError, NotFoundError
from app.languages import LANGUAGES
from app.llm import FakeModel, Model, ModelUnavailableError, OllamaModel
from app.translate import translate
from app.writeback import build_transaction

FhirId = Annotated[str, Field(pattern=r"^[A-Za-z0-9\-.]{1,64}$")]


class Requester(BaseModel):
    """The logged-in doctor who asked for the explanation (from the backend)."""

    reference: Annotated[str, Field(pattern=r"^Practitioner/[A-Za-z0-9\-.]{1,64}$")]
    display: Annotated[str, Field(max_length=200)]


class ExplanationRequest(BaseModel):
    patient_id: FhirId
    report_id: FhirId
    #: The explanation is written and checked in German, then translated
    language: Literal["de", "en", "tr", "ar", "uk"] = "de"
    requested_by: Requester


class FactOut(BaseModel):
    id: str
    source: str
    loinc: str | None
    name: str
    value: str
    reference_range: str | None
    flag: Literal["low", "normal", "high", "none"]
    flag_text: str


class SentenceOut(BaseModel):
    text: str
    #: The checked German sentence it was translated from (same as text for German)
    text_de: str
    #: Fact ids (F1, ...) the sentence is about; empty for system sentences
    facts: list[str]
    #: The FHIR resources behind those facts
    sources: list[str]
    origin: Literal["model", "system"]


class RemovedOut(BaseModel):
    text: str
    problems: list[str]


class ExplanationResponse(BaseModel):
    #: The stored DocumentReference (docStatus "preliminary")
    document: str
    provenance: str
    report: str
    patient: str
    language: str
    model: str
    model_version: str
    reference_source: str
    facts: list[FactOut]
    sentences: list[SentenceOut]
    attempts: int
    removed: list[RemovedOut]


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

    @app.exception_handler(ExplanationRejectedError)
    async def rejected(_: Request, err: ExplanationRejectedError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "detail": "Die Erklärung hat die Prüfung nicht bestanden und wurde verworfen.",
                "problems": err.problems,
            },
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
            model_status = {"status": "ready", "name": info.name, "version": info.version}
        except ModelUnavailableError as err:
            model_status = {"status": "unavailable", "detail": str(err)}
        return JSONResponse(
            status_code=200 if fhir_up else 503,
            content={"fhir": "up" if fhir_up else "down", "model": model_status},
        )

    @app.post("/v1/explanations", response_model=ExplanationResponse)
    async def create_explanation(request: Request, body: ExplanationRequest) -> ExplanationResponse:
        """A checked plain-language explanation of one laboratory report,
        stored in FHIR as a preliminary DocumentReference with Provenance.
        422 if it fails the checks, 503 without a model."""
        fhir: FhirClient = request.app.state.fhir
        facts, panel = await load_facts(fhir, body.patient_id, body.report_id)
        model = request.app.state.model
        result = await explain(model, facts, panel)
        title = panel_title(facts, panel)
        translation = await translate(model, result, title, LANGUAGES[body.language])
        bundle = build_transaction(
            result, translation, title, body.requested_by.model_dump(), datetime.now(UTC)
        )
        _, document, provenance = await fhir.transaction(bundle)
        by_id = facts.by_id()
        return ExplanationResponse(
            document=document,
            provenance=provenance,
            report=facts.report,
            patient=facts.patient,
            language=body.language,
            model=result.model.name,
            model_version=result.model.version,
            reference_source=reference_table()["source"]["url"],
            facts=[
                FactOut(
                    id=f.id,
                    source=f.source,
                    loinc=f.loinc,
                    name=translation.names.get(f.id, f.name),
                    value=f.shown_value,
                    reference_range=f.range_text,
                    flag=f.flag,
                    flag_text=FLAG_TEXT[f.flag],
                )
                for f in facts.facts
            ],
            sentences=[
                SentenceOut(
                    text=s.text,
                    text_de=s.text_de,
                    facts=s.sources,
                    sources=[by_id[fid].source for fid in s.sources],
                    origin=s.origin,  # type: ignore[arg-type]
                )
                for s in translation.sentences
            ],
            attempts=result.attempts + translation.attempts,
            removed=[
                RemovedOut(text=r.text, problems=r.problems)
                for r in [*result.removed, *translation.removed]
            ],
        )

    return app


async def load_facts(
    fhir: FhirClient, patient_id: str, report_id: str
) -> tuple[ReportFacts, str | None]:
    """The report's facts and its panel code; 404 for another patient's report."""
    try:
        report, results = await fhir.report_with_results(report_id)
    except NotFoundError as err:
        raise HTTPException(404, "Befund nicht gefunden") from err
    if (report.get("subject") or {}).get("reference") != f"Patient/{patient_id}":
        # Same answer as for a missing report: reveal nothing about other patients.
        raise HTTPException(404, "Befund nicht gefunden")
    patient = await fhir.read("Patient", patient_id)
    gender = patient.get("gender")
    sex: Sex = gender if gender in ("male", "female") else None
    panel = (((report.get("code") or {}).get("coding") or [{}])[0]).get("code")
    return report_facts(report, results, sex), panel


app = create_app()
