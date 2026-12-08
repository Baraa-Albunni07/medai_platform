"""Documentation endpoints: create and update clinical data (write access).

Everything is written through the FHIR API. Every entry records its author
(the logged-in user) and time. Who may write what is decided by the user's
role (app.auth.WRITE_ROLES); status changes follow the same rules.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status

from app import builders, mappers
from app.auth import Area, CurrentUser, User, check_write, may_write
from app.fhir_client import FhirClient, entries
from app.models import (
    Allergy,
    CarePlan,
    Condition,
    Created,
    Encounter,
    Medication,
    Note,
    PatientDetail,
)
from app.recorder import Recorder
from app.routers.patients import Fhir, PatientId
from app.status import STATUS_RULES, apply_status, belongs_to, is_entered_in_error
from app.write_models import (
    AllergyInput,
    CarePlanInput,
    ConditionInput,
    EncounterInput,
    LabInput,
    MedicationInput,
    NoteInput,
    PatientInput,
    StatusChange,
    VitalsInput,
)

router = APIRouter(prefix="/patients", tags=["documentation"])

ResourceId = Annotated[str, Path(pattern=r"^[A-Za-z0-9\-.]{1,64}$")]
StatusKind = Literal[
    "conditions", "allergies", "medications", "encounters", "careplans", "notes", "observations"
]


def get_recorder(request: Request) -> Recorder:
    return request.app.state.recorder


RecorderDep = Annotated[Recorder, Depends(get_recorder)]

# The logged-in user, if their role may document in the given area (else 403).
PatientWriter = Annotated[User, Depends(may_write("patients"))]
EncounterWriter = Annotated[User, Depends(may_write("encounters"))]
VitalsWriter = Annotated[User, Depends(may_write("vitals"))]
LabWriter = Annotated[User, Depends(may_write("labs"))]
ConditionWriter = Annotated[User, Depends(may_write("conditions"))]
AllergyWriter = Annotated[User, Depends(may_write("allergies"))]
MedicationWriter = Annotated[User, Depends(may_write("medications"))]
CarePlanWriter = Annotated[User, Depends(may_write("careplans"))]
NoteWriter = Annotated[User, Depends(may_write("notes"))]


def utc_now() -> datetime:
    return datetime.now(UTC)


async def _ready(fhir: FhirClient, recorder: Recorder, user: User, patient_id: str) -> dict:
    """Patient must exist (else 404) and the user's Practitioner must be
    registered. Returns the reference to the user as author of the entry."""
    _, by = await asyncio.gather(fhir.read("Patient", patient_id), recorder.ensure(fhir, user))
    return by


async def _check_belongs(
    fhir: FhirClient, patient_id: str, resource_type: str, ids: list[str]
) -> list[dict]:
    """Referenced encounters/conditions must belong to the same patient.
    Returns the referenced resources."""
    resources = []
    for resource_id in ids:
        resource = await fhir.read(resource_type, resource_id)
        if not belongs_to(resource, patient_id) or is_entered_in_error(resource):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"{resource_type}/{resource_id} gehört nicht zu diesem Patienten",
            )
        resources.append(resource)
    return resources


# --- Patient -----------------------------------------------------------------


@router.post("", response_model=PatientDetail, status_code=status.HTTP_201_CREATED)
async def create_patient(fhir: Fhir, _: PatientWriter, data: PatientInput) -> PatientDetail:
    """Register a new patient; a medical record number (MRN) is assigned."""
    stored = await fhir.create(builders.build_patient(data, builders.new_mrn()))
    return mappers.to_patient_detail(stored, today=date.today())


@router.put("/{patient_id}", response_model=PatientDetail)
async def update_patient(
    fhir: Fhir, _: PatientWriter, patient_id: PatientId, data: PatientInput
) -> PatientDetail:
    """Update demographics. Fails with 409 if someone else changed the patient meanwhile."""
    existing = await fhir.read("Patient", patient_id)
    version = (existing.get("meta") or {}).get("versionId")
    stored = await fhir.update(builders.apply_patient_update(existing, data), version)
    return mappers.to_patient_detail(stored, today=date.today())


# --- Encounter ---------------------------------------------------------------


@router.post(
    "/{patient_id}/encounters", response_model=Encounter, status_code=status.HTTP_201_CREATED
)
async def create_encounter(
    fhir: Fhir,
    recorder: RecorderDep,
    user: EncounterWriter,
    patient_id: PatientId,
    data: EncounterInput,
) -> Encounter:
    """Admit the patient / open a visit (status in-progress)."""
    by = await _ready(fhir, recorder, user, patient_id)
    stored = await fhir.create(builders.build_encounter(data, patient_id, utc_now(), by=by))
    return mappers.to_encounter(stored)


# --- Observations ------------------------------------------------------------


async def _latest_height(fhir: FhirClient, patient_id: str) -> float | None:
    bundle = await fhir.search(
        "Observation",
        {"patient": patient_id, "code": "http://loinc.org|8302-2", "_sort": "-date", "_count": 1},
    )
    found = entries(bundle)
    return (found[0].get("valueQuantity") or {}).get("value") if found else None


@router.post("/{patient_id}/vitals", response_model=Created, status_code=status.HTTP_201_CREATED)
async def create_vitals(
    fhir: Fhir, recorder: RecorderDep, user: VitalsWriter, patient_id: PatientId, data: VitalsInput
) -> Created:
    """Record a set of vital signs in one go (stored atomically). BMI is derived."""
    by = await _ready(fhir, recorder, user, patient_id)
    if data.encounter_id:
        await _check_belongs(fhir, patient_id, "Encounter", [data.encounter_id])
    height = (
        await _latest_height(fhir, patient_id)
        if data.weight is not None and data.height is None
        else None
    )
    ids = await fhir.transaction(builders.build_vitals(data, patient_id, utc_now(), height, by=by))
    return Created(id=ids[0], ids=ids)


@router.post("/{patient_id}/labs", response_model=Created, status_code=status.HTTP_201_CREATED)
async def create_lab(
    fhir: Fhir, recorder: RecorderDep, user: LabWriter, patient_id: PatientId, data: LabInput
) -> Created:
    """Enter a lab result manually (code and unit from the lab catalog)."""
    by = await _ready(fhir, recorder, user, patient_id)
    if data.encounter_id:
        await _check_belongs(fhir, patient_id, "Encounter", [data.encounter_id])
    stored = await fhir.create(builders.build_lab(data, patient_id, utc_now(), by=by))
    return Created(id=stored["id"], ids=[stored["id"]])


# --- Condition, allergy, medication -----------------------------------------


@router.post(
    "/{patient_id}/conditions", response_model=Condition, status_code=status.HTTP_201_CREATED
)
async def create_condition(
    fhir: Fhir,
    recorder: RecorderDep,
    user: ConditionWriter,
    patient_id: PatientId,
    data: ConditionInput,
) -> Condition:
    by = await _ready(fhir, recorder, user, patient_id)
    if data.encounter_id:
        await _check_belongs(fhir, patient_id, "Encounter", [data.encounter_id])
    stored = await fhir.create(builders.build_condition(data, patient_id, utc_now(), by=by))
    return mappers.to_condition(stored)


@router.post("/{patient_id}/allergies", response_model=Allergy, status_code=status.HTTP_201_CREATED)
async def create_allergy(
    fhir: Fhir,
    recorder: RecorderDep,
    user: AllergyWriter,
    patient_id: PatientId,
    data: AllergyInput,
) -> Allergy:
    by = await _ready(fhir, recorder, user, patient_id)
    stored = await fhir.create(builders.build_allergy(data, patient_id, utc_now(), by=by))
    return mappers.to_allergy(stored)


@router.post(
    "/{patient_id}/medications", response_model=Medication, status_code=status.HTTP_201_CREATED
)
async def create_medication(
    fhir: Fhir,
    recorder: RecorderDep,
    user: MedicationWriter,
    patient_id: PatientId,
    data: MedicationInput,
) -> Medication:
    """Prescribe a medication (status active)."""
    by = await _ready(fhir, recorder, user, patient_id)
    reason_display = None
    if data.reason_condition_id:
        [condition] = await _check_belongs(
            fhir, patient_id, "Condition", [data.reason_condition_id]
        )
        reason_display = mappers.concept_text(condition.get("code"))
    if data.encounter_id:
        await _check_belongs(fhir, patient_id, "Encounter", [data.encounter_id])
    stored = await fhir.create(
        builders.build_medication(data, patient_id, utc_now(), reason_display, by=by)
    )
    return mappers.to_medication(stored)


# --- Care plan, note ---------------------------------------------------------


@router.post(
    "/{patient_id}/careplans", response_model=CarePlan, status_code=status.HTTP_201_CREATED
)
async def create_careplan(
    fhir: Fhir,
    recorder: RecorderDep,
    user: CarePlanWriter,
    patient_id: PatientId,
    data: CarePlanInput,
) -> CarePlan:
    by = await _ready(fhir, recorder, user, patient_id)
    await _check_belongs(fhir, patient_id, "Condition", data.condition_ids)
    stored = await fhir.create(builders.build_careplan(data, patient_id, utc_now(), by=by))
    return mappers.to_careplan(stored)


@router.post("/{patient_id}/notes", response_model=Note, status_code=status.HTTP_201_CREATED)
async def create_note(
    fhir: Fhir, recorder: RecorderDep, user: NoteWriter, patient_id: PatientId, data: NoteInput
) -> Note:
    by = await _ready(fhir, recorder, user, patient_id)
    if data.encounter_id:
        await _check_belongs(fhir, patient_id, "Encounter", [data.encounter_id])
    stored = await fhir.create(builders.build_note(data, patient_id, utc_now(), by=by))
    return mappers.to_note(stored)


# --- Status changes ----------------------------------------------------------


def status_area(kind: StatusKind, resource: dict) -> Area:
    """The documentation area a status change belongs to. Observations are
    vital signs or lab results, told apart by their category."""
    if kind != "observations":
        return kind
    codes = {
        coding.get("code")
        for category in resource.get("category") or []
        for coding in category.get("coding") or []
    }
    return "vitals" if "vital-signs" in codes else "labs"


@router.patch("/{patient_id}/{kind}/{resource_id}", response_model=Created)
async def change_status(
    fhir: Fhir,
    user: CurrentUser,
    patient_id: PatientId,
    kind: StatusKind,
    resource_id: ResourceId,
    change: StatusChange,
) -> Created:
    """Change the status of a documented entry, e.g. resolve a diagnosis, stop a
    medication, discharge a visit, or mark an entry as entered in error.
    Entries are never deleted."""
    resource_type, _ = STATUS_RULES[kind]
    resource = await fhir.read(resource_type, resource_id)
    if not belongs_to(resource, patient_id):
        # Same answer as for a missing resource: do not reveal other patients' data.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    check_write(user, status_area(kind, resource))
    version = (resource.get("meta") or {}).get("versionId")
    updated = apply_status(kind, resource, change.status, change.effective_date, utc_now())
    await fhir.update(updated, version)
    return Created(id=resource_id, ids=[resource_id])
