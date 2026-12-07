"""Start page data: key figures and the open visits across all patients."""

from __future__ import annotations

import asyncio
from datetime import date

from fastapi import APIRouter
from pydantic import BaseModel

from app import mappers
from app.builders import MRN_SYSTEM
from app.mappers import ARCHIVE_ENDPOINT
from app.models import Encounter, PatientSummary
from app.routers.patients import Fhir

router = APIRouter(prefix="/worklist", tags=["worklist"])


class OpenEncounter(Encounter):
    patient: PatientSummary | None


class Worklist(BaseModel):
    patients_total: int
    patients_registered: int  # created in MedAI (record number MEDAI-…)
    open_encounters_total: int
    archived_studies: int
    open_encounters: list[OpenEncounter]


@router.get("", response_model=Worklist)
async def worklist(fhir: Fhir) -> Worklist:
    count = {"_summary": "count"}
    patients, registered, archived, encounters = await asyncio.gather(
        fhir.search("Patient", count),
        fhir.search("Patient", {**count, "identifier": f"{MRN_SYSTEM}|"}),
        fhir.search("ImagingStudy", {**count, "endpoint": ARCHIVE_ENDPOINT}),
        fhir.search_all(
            "Encounter",
            {
                "status": "in-progress",
                "_include": "Encounter:subject",
                "_sort": "-date",
                "_count": 100,
            },
            max_pages=2,
        ),
    )
    today = date.today()
    people = {
        r["id"]: mappers.to_patient_summary(r, today)
        for r in encounters
        if r.get("resourceType") == "Patient"
    }
    open_encounters = []
    for resource in encounters:
        if resource.get("resourceType") != "Encounter":
            continue
        patient_id = ((resource.get("subject") or {}).get("reference") or "").split("/")[-1]
        open_encounters.append(
            OpenEncounter(
                **mappers.to_encounter(resource).model_dump(), patient=people.get(patient_id)
            )
        )
    return Worklist(
        patients_total=patients.get("total", 0),
        patients_registered=registered.get("total", 0),
        open_encounters_total=len(open_encounters),
        archived_studies=archived.get("total", 0),
        open_encounters=mappers.sort_newest_first(open_encounters, "start"),
    )
