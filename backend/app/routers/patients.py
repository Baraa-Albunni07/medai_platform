"""Patient record endpoints."""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Request

from app import mappers
from app.fhir_client import FhirClient, entries
from app.models import Condition, LabSeries, Medication, PatientDetail, PatientPage

router = APIRouter(prefix="/patients", tags=["patients"])

# FHIR id syntax (R4 spec): validated so user input never alters the request path.
PatientId = Annotated[str, Path(pattern=r"^[A-Za-z0-9\-.]{1,64}$")]


def get_fhir(request: Request) -> FhirClient:
    return request.app.state.fhir


Fhir = Annotated[FhirClient, Depends(get_fhir)]


@router.get("", response_model=PatientPage)
async def search_patients(
    fhir: Fhir,
    name: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PatientPage:
    """Search patients by (part of) a name, sorted by family name."""
    params = {
        "_count": page_size,
        "_offset": (page - 1) * page_size,
        "_sort": "family,given",
        "_total": "accurate",
    }
    if name:
        params["name"] = name
    bundle = await fhir.search("Patient", params)
    return PatientPage(
        items=[mappers.to_patient_summary(p) for p in entries(bundle)],
        total=bundle.get("total", 0),
        page=page,
        page_size=page_size,
    )


@router.get("/{patient_id}", response_model=PatientDetail)
async def get_patient(fhir: Fhir, patient_id: PatientId) -> PatientDetail:
    patient = await fhir.read("Patient", patient_id)
    return mappers.to_patient_detail(patient, today=date.today())


async def _search_for_patient(
    fhir: FhirClient, patient_id: str, resource_type: str, params: dict
) -> list[dict]:
    """Search a patient's resources; 404 if the patient does not exist.

    Without the read, an unknown patient would look like a patient with an
    empty record. Both requests run in parallel.
    """
    _, resources = await asyncio.gather(
        fhir.read("Patient", patient_id),
        fhir.search_all(resource_type, {"patient": patient_id, "_count": 500, **params}),
    )
    return resources


@router.get("/{patient_id}/conditions", response_model=list[Condition])
async def get_conditions(
    fhir: Fhir,
    patient_id: PatientId,
    clinical_status: Literal["active", "resolved", "inactive", "recurrence", "relapse", "remission"]
    | None = None,
) -> list[Condition]:
    """Diagnoses, newest onset first."""
    params = {"clinical-status": clinical_status} if clinical_status else {}
    resources = await _search_for_patient(fhir, patient_id, "Condition", params)
    return mappers.sort_newest_first([mappers.to_condition(c) for c in resources], "onset")


@router.get("/{patient_id}/labs", response_model=list[LabSeries])
async def get_labs(fhir: Fhir, patient_id: PatientId) -> list[LabSeries]:
    """Numeric lab results grouped by test into time series, for trend charts."""
    resources = await _search_for_patient(
        fhir, patient_id, "Observation", {"category": "laboratory"}
    )
    return mappers.to_lab_series(resources)


@router.get("/{patient_id}/medications", response_model=list[Medication])
async def get_medications(
    fhir: Fhir,
    patient_id: PatientId,
    status: Literal["active", "completed", "stopped", "on-hold", "cancelled"] | None = None,
) -> list[Medication]:
    """Medication orders, newest first."""
    params = {"status": status} if status else {}
    resources = await _search_for_patient(fhir, patient_id, "MedicationRequest", params)
    return mappers.sort_newest_first([mappers.to_medication(m) for m in resources], "authored_on")
