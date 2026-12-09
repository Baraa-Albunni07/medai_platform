"""P1 report explainer overview: recent explanations of all patients and the
status of the module and its language model (for the module's own page)."""

from __future__ import annotations

from datetime import date

import httpx
from fastapi import APIRouter, Request
from pydantic import BaseModel

from app import mappers
from app.models import Explanation, PatientSummary
from app.routers.patients import Fhir

router = APIRouter(prefix="/explainer", tags=["explanations"])


class ExplanationWithPatient(Explanation):
    patient: PatientSummary | None


class ExplainerStatus(BaseModel):
    #: "ready", "model-unavailable" (module up, model not loaded or missing) or "unreachable"
    status: str
    model: str | None = None
    model_version: str | None = None
    detail: str | None = None


@router.get("/explanations", response_model=list[ExplanationWithPatient])
async def recent_explanations(fhir: Fhir) -> list[ExplanationWithPatient]:
    """The 50 newest explanations of all patients, each with its patient
    (discarded ones are hidden)."""
    bundle = await fhir.search(
        "DocumentReference",
        {
            "category": "|".join(mappers.EXPLANATION_CATEGORY),
            "_include": "DocumentReference:subject",
            "_sort": "-date",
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
    for document in resources:
        if document.get("resourceType") != "DocumentReference":
            continue
        if document.get("status") == "entered-in-error" or not mappers.is_explanation(document):
            continue
        patient_id = ((document.get("subject") or {}).get("reference") or "").split("/")[-1]
        explanation = mappers.to_explanation(document)
        result.append(
            ExplanationWithPatient(**explanation.model_dump(), patient=patients.get(patient_id))
        )
    return result


@router.get("/status", response_model=ExplainerStatus)
async def explainer_status(request: Request) -> ExplainerStatus:
    """Whether the P1 module answers and its language model is ready."""
    settings = request.app.state.settings
    try:
        response = await request.app.state.p1_http.get(f"{settings.p1_url}/health", timeout=10)
        health = response.json()
    except (httpx.HTTPError, ValueError):
        return ExplainerStatus(status="unreachable", detail="Befund-Erklärer (P1) nicht erreichbar")
    model = health.get("model") or {}
    if model.get("status") == "ready":
        return ExplainerStatus(
            status="ready", model=model.get("name"), model_version=model.get("version")
        )
    return ExplainerStatus(status="model-unavailable", detail=model.get("detail"))
