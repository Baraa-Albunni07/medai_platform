"""Imaging archive: all studies whose images are in Orthanc, with their patient."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter

from app import mappers
from app.mappers import ARCHIVE_ENDPOINT
from app.models import ImagingStudy, PatientSummary
from app.routers.patients import Fhir
from app.status import is_entered_in_error

router = APIRouter(prefix="/imaging", tags=["imaging"])


class ArchivedStudy(ImagingStudy):
    patient: PatientSummary | None


@router.get("/studies", response_model=list[ArchivedStudy])
async def archived_studies(fhir: Fhir) -> list[ArchivedStudy]:
    """Studies with images in the archive, newest first, each with its patient."""
    resources = await fhir.search_all(
        "ImagingStudy",
        {
            "endpoint": ARCHIVE_ENDPOINT,
            "_include": "ImagingStudy:subject",  # patients in the same response
            "_count": 200,
        },
    )
    today = date.today()
    patients = {
        r["id"]: mappers.to_patient_summary(r, today)
        for r in resources
        if r.get("resourceType") == "Patient"
    }
    studies = []
    for resource in resources:
        if resource.get("resourceType") != "ImagingStudy" or is_entered_in_error(resource):
            continue
        study = mappers.to_imaging_study(resource)
        patient_id = ((resource.get("subject") or {}).get("reference") or "").split("/")[-1]
        studies.append(ArchivedStudy(**study.model_dump(), patient=patients.get(patient_id)))
    return mappers.sort_newest_first(studies, "started")
