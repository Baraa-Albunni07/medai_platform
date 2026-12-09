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

from app.analysis import Analysis, analyse_ecg
from app.config import Settings, get_settings
from app.fhir import FhirClient, FhirError, NotFoundError
from app.model import FakeModel, Model, ModelUnavailableError, OnnxModel, Unavailable
from app.signal import EcgDataError, read_ecg

FhirId = Annotated[str, Field(pattern=r"^[A-Za-z0-9\-.]{1,64}$")]


class AnalysisRequest(BaseModel):
    patient_id: FhirId
    ecg_id: FhirId  # the ECG Observation
    #: occlusion analysis (about 130 extra model runs, ~2 s on a laptop CPU)
    explain: bool = True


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


# Display order of the leads (the model's input order differs: aVL, aVF, aVR)
DISPLAY_LEADS = ["I", "II", "III", "aVR", "aVL", "aVF", "V1", "V2", "V3", "V4", "V5", "V6"]


def evidence(result: Analysis) -> list[EvidenceOut]:
    occ = result.occlusion
    if occ is None:
        return []
    index = [result.leads.index(name) for name in DISPLAY_LEADS]
    return [
        EvidenceOut(
            code=finding.code,
            leads=[
                LeadDrop(lead=name, drop=round(float(occ.leads[i, k]), 4))
                for name, i in zip(DISPLAY_LEADS, index, strict=True)
            ],
            segment_seconds=occ.segment_seconds,
            segments=[[round(float(v), 4) for v in occ.segments[i, :, k]] for i in index],
        )
        for k, finding in enumerate(result.findings)
    ]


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
        """The six findings for one ECG with the measured rhythm, hints where
        model and measurement disagree, and the occlusion analysis (nothing
        stored yet). 404 if the ECG does not exist or belongs to another patient."""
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
        result = analyse_ecg(model, ecg, explain=body.explain)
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
            findings=[FindingOut(**vars(f)) for f in result.findings],
            rhythm=RhythmOut(
                heart_rate=result.rhythm.heart_rate,
                rr_variation=result.rhythm.rr_variation,
                beats=len(result.rhythm.r_peaks),
                r_peaks=result.rhythm.r_peaks,
                rr_ms=result.rhythm.rr_ms,
            ),
            hints=result.hints,
            evidence=evidence(result),
        )

    return app


app = create_app()
