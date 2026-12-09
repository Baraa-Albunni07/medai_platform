"""K1 ECG analysis overview: recent analyses of all patients, the status of
the module and its model, and the module's external validation (for the
module's own page)."""

from __future__ import annotations

from datetime import date

import httpx
from fastapi import APIRouter, Request
from pydantic import BaseModel

from app import mappers
from app.models import EcgAnalysis, PatientSummary
from app.routers.patients import Fhir

router = APIRouter(prefix="/ecg-analysis", tags=["ecg-analyses"])


class EcgAnalysisWithPatient(EcgAnalysis):
    patient: PatientSummary | None


class Metric(BaseModel):
    value: float | None
    low: float | None  # 95 % bootstrap interval
    high: float | None


class ValidationFinding(BaseModel):
    code: str
    label: str
    threshold: float
    positives: int
    sensitivity: Metric
    specificity: Metric
    ppv: Metric
    f1: Metric
    auroc: Metric
    f1_paper: float | None  # the model authors' test set (Ribeiro et al. 2020, Table 2)


class EcgValidation(BaseModel):
    date: str
    dataset: str
    folds: list[int]
    analysed: int
    findings: list[ValidationFinding]


class EcgModuleStatus(BaseModel):
    #: "ready", "model-unavailable" (module up, model not converted) or "unreachable"
    status: str
    model: str | None = None
    model_version: str | None = None
    detail: str | None = None
    validation: EcgValidation | None = None


@router.get("/analyses", response_model=list[EcgAnalysisWithPatient])
async def recent_analyses(fhir: Fhir) -> list[EcgAnalysisWithPatient]:
    """The 50 newest AI ECG analyses of all patients, each with its patient
    (discarded ones are hidden)."""
    bundle = await fhir.search(
        "DiagnosticReport",
        {
            "category": "|".join(mappers.ECG_ANALYSIS_CATEGORY),
            "_include": "DiagnosticReport:subject",
            "_sort": "-issued",
            "_count": 50,
        },
    )
    resources = [e["resource"] for e in bundle.get("entry", []) if "resource" in e]
    today = date.today()
    patients = {
        r["id"]: mappers.to_patient_summary(r, today)
        for r in resources
        if r.get("resourceType") == "Patient"
    }
    result = []
    for report in resources:
        if report.get("resourceType") != "DiagnosticReport":
            continue
        if report.get("status") == "entered-in-error" or not mappers.is_ecg_analysis(report):
            continue
        patient_id = ((report.get("subject") or {}).get("reference") or "").split("/")[-1]
        analysis = mappers.to_ecg_analysis(report)
        result.append(
            EcgAnalysisWithPatient(**analysis.model_dump(), patient=patients.get(patient_id))
        )
    return result


def _metric(entry: dict | None) -> Metric:
    entry = entry or {}
    low, high = (entry.get("ci95") or [None, None])[:2]
    return Metric(value=entry.get("value"), low=low, high=high)


def to_validation(summary: dict) -> EcgValidation:
    """The parts of the module's summary.json (eval/summarize.py) the page shows."""
    run = summary.get("run") or {}
    findings = [
        ValidationFinding(
            code=code,
            label=r.get("label") or code,
            threshold=r["threshold"],
            positives=r["positives"],
            sensitivity=_metric(r.get("sensitivity")),
            specificity=_metric(r.get("specificity")),
            ppv=_metric(r.get("ppv")),
            f1=_metric(r.get("f1")),
            auroc=_metric(r.get("auroc")),
            f1_paper=(r.get("paper") or {}).get("f1"),
        )
        for code, r in (summary.get("findings") or {}).items()
    ]
    return EcgValidation(
        date=run.get("date", ""),
        dataset=run.get("dataset", ""),
        folds=run.get("folds") or [],
        analysed=summary.get("analysed", 0),
        findings=findings,
    )


@router.get("/status", response_model=EcgModuleStatus)
async def module_status(request: Request) -> EcgModuleStatus:
    """Whether the K1 module answers and its model is ready, with the
    module's external validation if it has one."""
    settings = request.app.state.settings
    http = request.app.state.k1_http
    try:
        health = (await http.get(f"{settings.k1_url}/health", timeout=10)).json()
    except (httpx.HTTPError, ValueError):
        return EcgModuleStatus(status="unreachable", detail="EKG-Analyse (K1) nicht erreichbar")
    validation = None
    try:
        response = await http.get(f"{settings.k1_url}/v1/validation", timeout=10)
        if response.status_code == 200:
            validation = to_validation(response.json())
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        validation = None  # the page works without it
    model = health.get("model") or {}
    if model.get("status") == "ready":
        return EcgModuleStatus(
            status="ready",
            model=model.get("name"),
            model_version=model.get("version"),
            validation=validation,
        )
    return EcgModuleStatus(
        status="model-unavailable", detail=model.get("detail"), validation=validation
    )
