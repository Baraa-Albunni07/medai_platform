"""K1 ECG analysis: a pretrained network assesses a 12-lead ECG.

A module of the MedAI platform. It reads the ECG from the FHIR server, runs
the model of Ribeiro et al. (2020) on it and writes the result back to FHIR
as a preliminary report, which only a doctor can release (in the platform
backend). It has no database and no access to any other component's
internals.

The API is meant for the platform backend inside the Docker network (the
backend checks who may ask); it is not published to the outside.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.analysis import Analysis, analyse_ecg, evidence_dicts, rhythm_dict
from app.config import Settings, get_settings
from app.fhir import FhirClient, FhirError, NotFoundError
from app.model import (
    FakeModel,
    Model,
    ModelInfo,
    ModelUnavailableError,
    OnnxModel,
    Unavailable,
)
from app.signal import Ecg, EcgDataError, read_ecg
from app.writeback import build_transaction

FhirId = Annotated[str, Field(pattern=r"^[A-Za-z0-9\-.]{1,64}$")]
# written by eval/summarize.py, bundled into the image (see Dockerfile)
VALIDATION_SUMMARY = Path(__file__).resolve().parent.parent / "eval" / "results" / "summary.json"


class AnalysisRequest(BaseModel):
    patient_id: FhirId
    ecg_id: FhirId  # the ECG Observation
    #: occlusion analysis (about 130 extra model runs, ~2 s on a laptop CPU)
    explain: bool = True


class Requester(BaseModel):
    """The logged-in doctor who asked for the analysis (from the backend)."""

    reference: Annotated[str, Field(pattern=r"^Practitioner/[A-Za-z0-9\-.]{1,64}$")]
    display: Annotated[str, Field(max_length=200)]


class ReportRequest(BaseModel):
    patient_id: FhirId
    ecg_id: FhirId
    requested_by: Requester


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


class RhythmOut(BaseModel):
    """Measured by code (QRS detection), not by the model."""

    heart_rate: float | None  # beats per minute, None if not measurable
    rr_variation: float | None  # SD / mean of the RR intervals
    beats: int
    r_peaks: list[float]  # seconds from the start of the recording
    rr_ms: list[float]


class LeadDrop(BaseModel):
    lead: str
    drop: float  # probability drop when the lead is hidden (positive: supported)


class EvidenceOut(BaseModel):
    """Occlusion analysis for one finding: what the model reacted to."""

    code: str
    leads: list[LeadDrop]  # in the order I, II, III, aVR, aVL, aVF, V1-V6
    segment_seconds: float
    segments: list[list[float]]  # per lead (same order), one value per segment


class AnalysisResponse(BaseModel):
    ecg_id: str
    seconds: float
    sampling_rate: float
    model: ModelOut
    findings: list[FindingOut]
    rhythm: RhythmOut
    hints: list[str]  # where model and measured rate disagree
    evidence: list[EvidenceOut]  # empty without explain


class ReportResponse(AnalysisResponse):
    report: str  # "DiagnosticReport/<id>", status preliminary
    observations: list[str]  # six findings (model order), then the heart rate
    provenance: str


def response_fields(ecg_id: str, ecg: Ecg, info: ModelInfo, result: Analysis) -> dict:
    return {
        "ecg_id": ecg_id,
        "seconds": round(ecg.seconds, 2),
        "sampling_rate": ecg.rate,
        "model": ModelOut(
            name=info.name,
            version=info.version,
            citation=info.citation,
            weights=info.weights,
            license=info.license,
        ),
        "findings": [FindingOut(**vars(f)) for f in result.findings],
        "rhythm": RhythmOut(**rhythm_dict(result.rhythm)),
        "hints": result.hints,
        "evidence": [EvidenceOut(**e) for e in evidence_dicts(result)],
    }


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

    async def load_ecg(request: Request, patient_id: str, ecg_id: str) -> dict:
        """The ECG Observation; 404 if missing, withdrawn or another patient's."""
        fhir: FhirClient = request.app.state.fhir
        try:
            observation = await fhir.read("Observation", ecg_id)
        except NotFoundError as err:
            raise HTTPException(404, "EKG nicht gefunden") from err
        subject = (observation.get("subject") or {}).get("reference")
        if subject != f"Patient/{patient_id}" or observation.get("status") == "entered-in-error":
            raise HTTPException(404, "EKG nicht gefunden")
        return observation

    @app.get("/v1/validation")
    async def validation() -> JSONResponse:
        """Summary of the external validation on PTB-XL (EVALUATION.md),
        bundled with the module; 404 if it is missing."""
        if not VALIDATION_SUMMARY.exists():
            raise HTTPException(404, "Keine Validierung vorhanden")
        return JSONResponse(json.loads(VALIDATION_SUMMARY.read_text(encoding="utf-8")))

    @app.post("/v1/analyses", response_model=AnalysisResponse)
    async def analyse(request: Request, body: AnalysisRequest) -> AnalysisResponse:
        """The six findings for one ECG with the measured rhythm, hints where
        model and measurement disagree, and the occlusion analysis. Nothing is
        stored (preview, validation). 404 if the ECG does not exist or belongs
        to another patient."""
        model: Model = request.app.state.model
        info = model.info  # 503 early if the model is missing
        ecg = read_ecg(await load_ecg(request, body.patient_id, body.ecg_id))
        # CPU-bound (about 2 s with occlusion): off the event loop
        result = await asyncio.to_thread(analyse_ecg, model, ecg, body.explain)
        return AnalysisResponse(**response_fields(body.ecg_id, ecg, info, result))

    @app.post("/v1/reports", response_model=ReportResponse, status_code=201)
    async def create_report(request: Request, body: ReportRequest) -> ReportResponse:
        """Analyse one ECG (with occlusion) and store the result in FHIR as a
        preliminary DiagnosticReport with one Observation per finding, the
        measured heart rate, the model as Device and a Provenance, all in one
        transaction."""
        fhir: FhirClient = request.app.state.fhir
        model: Model = request.app.state.model
        info = model.info
        observation = await load_ecg(request, body.patient_id, body.ecg_id)
        ecg = read_ecg(observation)
        result = await asyncio.to_thread(analyse_ecg, model, ecg, True)
        bundle = build_transaction(
            result,
            info,
            observation,
            ecg.seconds,
            ecg.rate,
            body.requested_by.model_dump(),
            datetime.now(UTC),
        )
        refs = await fhir.transaction(bundle)
        # Device, 7 Observations, DiagnosticReport, Provenance (see build_transaction)
        return ReportResponse(
            **response_fields(body.ecg_id, ecg, info, result),
            report=refs[-2],
            observations=refs[1:-2],
            provenance=refs[-1],
        )

    return app


app = create_app()
