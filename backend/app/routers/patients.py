"""Patient record endpoints."""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Request

from app import mappers
from app.fhir_client import FhirClient, entries
from app.models import (
    Allergy,
    CarePlan,
    Condition,
    Encounter,
    ImagingStudy,
    Medication,
    Note,
    ObservationSeries,
    PatientDetail,
    PatientPage,
)
from app.status import is_entered_in_error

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
    birthdate: Annotated[date | None, Query(description="Exact date of birth")] = None,
    identifier: Annotated[
        str | None,
        Query(
            min_length=3,
            max_length=64,
            pattern=r"^[A-Za-z0-9\-.]+$",
            description="Patient number (e.g. MEDAI-1A2B3C4D) or full Synthea id",
        ),
    ] = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PatientPage:
    """Search patients by (part of) a name, exact date of birth and/or patient
    number; criteria combine. Sorted by family name."""
    params = {
        "_count": page_size,
        "_offset": (page - 1) * page_size,
        "_sort": "family,given",
        "_total": "accurate",
    }
    if name:
        params["name"] = name
    if birthdate:
        params["birthdate"] = birthdate.isoformat()
    if identifier:
        # Token search on the value matches any identifier system: our MRNs
        # (MEDAI-…) as well as the record numbers Synthea assigns.
        params["identifier"] = identifier
    bundle = await fhir.search("Patient", params)
    return PatientPage(
        items=[mappers.to_patient_summary(p, today=date.today()) for p in entries(bundle)],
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
    empty record. Both requests run in parallel. Entries marked
    "entered-in-error" are hidden: they stay in the FHIR history only.
    """
    _, resources = await asyncio.gather(
        fhir.read("Patient", patient_id),
        fhir.search_all(resource_type, {"patient": patient_id, "_count": 500, **params}),
    )
    return [r for r in resources if not is_entered_in_error(r)]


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


@router.get("/{patient_id}/labs", response_model=list[ObservationSeries])
async def get_labs(fhir: Fhir, patient_id: PatientId) -> list[ObservationSeries]:
    """Numeric lab results grouped by test into time series, for trend charts."""
    resources = await _search_for_patient(
        fhir, patient_id, "Observation", {"category": "laboratory"}
    )
    return mappers.to_observation_series(resources)


@router.get("/{patient_id}/vitals", response_model=list[ObservationSeries])
async def get_vitals(fhir: Fhir, patient_id: PatientId) -> list[ObservationSeries]:
    """Vital signs as time series; blood pressure is split into systolic and diastolic."""
    resources = await _search_for_patient(
        fhir, patient_id, "Observation", {"category": "vital-signs"}
    )
    return mappers.to_observation_series(resources)


@router.get("/{patient_id}/allergies", response_model=list[Allergy])
async def get_allergies(fhir: Fhir, patient_id: PatientId) -> list[Allergy]:
    """Allergies and intolerances, high criticality first."""
    resources = await _search_for_patient(fhir, patient_id, "AllergyIntolerance", {})
    allergies = [mappers.to_allergy(a) for a in resources]
    return sorted(allergies, key=lambda a: (a.criticality != "high", a.display.lower()))


@router.get("/{patient_id}/encounters", response_model=list[Encounter])
async def get_encounters(fhir: Fhir, patient_id: PatientId) -> list[Encounter]:
    """Encounters (visits, stays), newest first."""
    resources = await _search_for_patient(fhir, patient_id, "Encounter", {"_sort": "-date"})
    return mappers.sort_newest_first([mappers.to_encounter(e) for e in resources], "start")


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


@router.get("/{patient_id}/careplans", response_model=list[CarePlan])
async def get_careplans(fhir: Fhir, patient_id: PatientId) -> list[CarePlan]:
    """Treatment plans, active first, then newest first."""
    resources = await _search_for_patient(fhir, patient_id, "CarePlan", {})
    plans = mappers.sort_newest_first([mappers.to_careplan(p) for p in resources], "start")
    return sorted(plans, key=lambda p: p.status != "active")


@router.get("/{patient_id}/notes", response_model=list[Note])
async def get_notes(fhir: Fhir, patient_id: PatientId) -> list[Note]:
    """Clinical notes and reports with their text, newest first."""
    resources = await _search_for_patient(fhir, patient_id, "DocumentReference", {"_sort": "-date"})
    # AI explanations for patients are listed separately (GET .../explanations).
    notes = [mappers.to_note(d) for d in resources if not mappers.is_explanation(d)]
    return mappers.sort_newest_first(notes, "date")


@router.get("/{patient_id}/imaging", response_model=list[ImagingStudy])
async def get_imaging(fhir: Fhir, patient_id: PatientId) -> list[ImagingStudy]:
    """Imaging studies, newest first. `viewable` marks studies whose images are
    in the MedAI archive and can be opened in the viewer."""
    resources = await _search_for_patient(fhir, patient_id, "ImagingStudy", {"_sort": "-started"})
    return mappers.sort_newest_first([mappers.to_imaging_study(s) for s in resources], "started")
