"""K1 ECG analysis: a pretrained network assesses a 12-lead ECG.

A module of the MedAI platform. It reads the ECG from the FHIR server, runs
the model of Ribeiro et al. (2020) on it and (from step 4 on) writes the
result back to FHIR as a preliminary report. It has no database and no
access to any other component's internals.

The API is meant for the platform backend inside the Docker network (the
backend checks who may ask); it is not published to the outside.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.fhir import FhirClient, FhirError, NotFoundError
from app.model import (
    LABEL_TEXT,
    FakeModel,
    Model,
    ModelUnavailableError,
    OnnxModel,
    Unavailable,
)
from app.signal import EcgDataError, model_input, read_ecg

FhirId = Annotated[str, Field(pattern=r"^[A-Za-z0-9\-.]{1,64}$")]


class AnalysisRequest(BaseModel):
    patient_id: FhirId
    ecg_id: FhirId  # the ECG Observation


class FindingOut(BaseModel):
    code: str  # model label, e.g. "AF"
    label: str  # German name
    probability: float
    threshold: float  # chosen by the model's authors on their validation set
    positive: bool  # probability > threshold (as in the authors' evaluation)


class ModelOut(BaseModel):
    name: str
    version: str
    citation: str
    weights: str
    license: str


class AnalysisResponse(BaseModel):
    ecg_id: str
    seconds: float
    sampling_rate: float
    model: ModelOut
    findings: list[FindingOut]


def build_model(settings: Settings) -> Model | Unavailable:
    if settings.provider == "fake":
        return FakeModel()
    try:
        return OnnxModel(settings.model_dir)
    except ModelUnavailableError as err:
        return Unavailable(str(err))


def create_app(settings: Settings | None = None, model: Model | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient(timeout=30) as http:
            app.state.fhir = FhirClient(settings.fhir_base_url, http)
            app.state.model = model or build_model(settings)
            yield

    app = FastAPI(
        title="MedAI K1 ECG Analysis",
        version="0.1.0",
        description="Research prototype with public data. Not a medical device.",
        lifespan=lifespan,
    )

    @app.exception_handler(ModelUnavailableError)
    async def model_unavailable(_: Request, err: ModelUnavailableError) -> JSONResponse:
        return JSONResponse(
            status_code=503, content={"detail": f"EKG-Modell nicht verfügbar: {err}"}
        )

    @app.exception_handler(EcgDataError)
    async def bad_ecg(_: Request, err: EcgDataError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(err)})

    @app.exception_handler(FhirError)
    async def fhir_error(_: Request, __: FhirError) -> JSONResponse:
        return JSONResponse(status_code=502, content={"detail": "FHIR server error"})

    @app.get("/health")
    async def health(request: Request) -> JSONResponse:
        """Up as long as the FHIR server answers; the model status is reported,
        not required (it may not be converted yet)."""
        fhir_up = await request.app.state.fhir.ping()
        try:
            info = request.app.state.model.info
            model_status = {"status": "ready", "name": info.name, "version": info.version}
        except ModelUnavailableError as err:
            model_status = {"status": "unavailable", "detail": str(err)}
        return JSONResponse(
            status_code=200 if fhir_up else 503,
            content={"fhir": "up" if fhir_up else "down", "model": model_status},
        )

    @app.post("/v1/analyses", response_model=AnalysisResponse)
    async def analyse(request: Request, body: AnalysisRequest) -> AnalysisResponse:
        """Probabilities of the six findings for one ECG (nothing stored yet).
        404 if the ECG does not exist or belongs to another patient."""
        fhir: FhirClient = request.app.state.fhir
        model: Model = request.app.state.model
        info = model.info  # 503 early if the model is missing
        try:
            observation = await fhir.read("Observation", body.ecg_id)
        except NotFoundError as err:
            raise HTTPException(404, "EKG nicht gefunden") from err
        subject = (observation.get("subject") or {}).get("reference")
        if (
            subject != f"Patient/{body.patient_id}"
            or observation.get("status") == "entered-in-error"
        ):
            raise HTTPException(404, "EKG nicht gefunden")
        ecg = read_ecg(observation)
        x = model_input(ecg, info.leads, info.sampling_rate, info.length)
        probabilities = model.predict(x[None])[0]
        return AnalysisResponse(
            ecg_id=body.ecg_id,
            seconds=round(ecg.seconds, 2),
            sampling_rate=ecg.rate,
            model=ModelOut(
                name=info.name,
                version=info.version,
                citation=info.citation,
                weights=info.weights,
                license=info.license,
            ),
            findings=[
                FindingOut(
                    code=code,
                    label=LABEL_TEXT[code],
                    probability=round(float(p), 4),
                    threshold=threshold,
                    positive=bool(p > threshold),
                )
                for code, p, threshold in zip(
                    info.labels, probabilities, info.thresholds, strict=True
                )
            ],
        )

    return app


app = create_app()
