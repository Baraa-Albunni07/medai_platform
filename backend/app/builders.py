"""Build FHIR R4 resources from validated input.

Pure functions (the current time is passed in), so every resource shape is
unit-tested. Structures follow what Synthea produces, so new entries look
exactly like imported ones to every reader and to later AI modules.
"""

from __future__ import annotations

import base64
import secrets
from datetime import UTC, date, datetime, time

from app import catalog
from app.catalog import CatalogName
from app.write_models import (
    AllergyInput,
    CarePlanInput,
    CodedText,
    ConditionInput,
    EncounterInput,
    LabInput,
    MedicationInput,
    NoteInput,
    PatientInput,
    VitalsInput,
)

LOINC = "http://loinc.org"
UCUM = "http://unitsofmeasure.org"
OBS_CATEGORY = "http://terminology.hl7.org/CodeSystem/observation-category"
MRN_SYSTEM = "urn:medai:mrn"


class UnknownCodeError(ValueError):
    """A code was sent that is not in the catalog."""


def iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="seconds")


def day_start(value: date) -> str:
    return iso(datetime.combine(value, time(0, 0), tzinfo=UTC))


def coded(field: CodedText, catalog_name: CatalogName) -> dict:
    """CodeableConcept from a catalog code, or text only (free text entry)."""
    if field.code:
        item = catalog.lookup(catalog_name, field.code)
        if item is None:
            raise UnknownCodeError(f"Code {field.code} ist nicht im Katalog {catalog_name}")
        return {
            "coding": [{"system": item.system, "code": item.code, "display": item.display}],
            "text": item.display,
        }
    return {"text": field.text}


def ref(resource_type: str, resource_id: str | None) -> dict | None:
    return {"reference": f"{resource_type}/{resource_id}"} if resource_id else None


def _without_none(resource: dict) -> dict:
    return {k: v for k, v in resource.items() if v is not None and v != []}


# --- Patient -----------------------------------------------------------------

MARITAL_DISPLAY = {
    "S": "Never Married",
    "M": "Married",
    "D": "Divorced",
    "W": "Widowed",
    "T": "Domestic partner",
    "UNK": "unknown",
}
LANGUAGE_DISPLAY = {
    "de": "Deutsch",
    "en": "English",
    "tr": "Türkçe",
    "ar": "العربية",
    "ru": "Русский",
    "pl": "Polski",
    "uk": "Українська",
    "fr": "Français",
    "es": "Español",
    "it": "Italiano",
}


def language_display(code: str) -> str:
    """Display name by primary language subtag: "en-US" -> "English"."""
    return LANGUAGE_DISPLAY.get(code.split("-")[0], code)


def new_mrn() -> str:
    return f"MEDAI-{secrets.token_hex(4).upper()}"


def patient_fields(data: PatientInput) -> dict:
    """The Patient elements the form manages (other elements are left untouched)."""
    address = _without_none(
        {
            "line": [data.address_line] if data.address_line else None,
            "city": data.city,
            "postalCode": data.postal_code,
            "country": data.country,
        }
    )
    return {
        "name": [{"use": "official", "family": data.family, "given": data.given.split()}],
        "gender": data.gender,
        "birthDate": data.birth_date.isoformat(),
        "telecom": [{"system": "phone", "value": data.phone, "use": "home"}]
        if data.phone
        else None,
        "address": [address] if address else None,
        "maritalStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/v3-MaritalStatus",
                    "code": data.marital_status,
                    "display": MARITAL_DISPLAY[data.marital_status],
                }
            ],
            "text": MARITAL_DISPLAY[data.marital_status],
        }
        if data.marital_status
        else None,
        "communication": [
            {
                "language": {
                    "coding": [
                        {
                            "system": "urn:ietf:bcp:47",
                            "code": data.language,
                            "display": language_display(data.language),
                        }
                    ],
                    "text": language_display(data.language),
                }
            }
        ]
        if data.language
        else None,
    }


def build_patient(data: PatientInput, mrn: str) -> dict:
    return _without_none(
        {
            "resourceType": "Patient",
            "active": True,
            "identifier": [
                {
                    "system": MRN_SYSTEM,
                    "value": mrn,
                    "type": {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/v2-0203",
                                "code": "MR",
                                "display": "Medical Record Number",
                            }
                        ]
                    },
                }
            ],
            **patient_fields(data),
        }
    )


def apply_patient_update(existing: dict, data: PatientInput) -> dict:
    """Replace the managed elements, keep everything else (e.g. Synthea extensions)."""
    updated = {**existing}
    for key, value in patient_fields(data).items():
        if value is None:
            updated.pop(key, None)
        else:
            updated[key] = value
    updated.pop("meta", None)
    return updated


# --- Encounter ---------------------------------------------------------------

ENCOUNTER_CLASS_DISPLAY = {"AMB": "ambulatory", "IMP": "inpatient encounter", "EMER": "emergency"}


def build_encounter(data: EncounterInput, patient_id: str, now: datetime, *, by: dict) -> dict:
    start = data.start or now
    return _without_none(
        {
            "resourceType": "Encounter",
            "status": "in-progress",
            "class": {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                "code": data.class_code,
                "display": ENCOUNTER_CLASS_DISPLAY[data.class_code],
            },
            "type": [coded(data.type, "encounter_types")] if data.type else None,
            "subject": ref("Patient", patient_id),
            "participant": [{"individual": by}],
            "period": {"start": iso(start)},
            "reasonCode": [coded(data.reason, "conditions")] if data.reason else None,
        }
    )


# --- Observations ------------------------------------------------------------

# (input field, LOINC code, display, UCUM unit)
VITAL_SIGNS = [
    ("heart_rate", "8867-4", "Heart rate", "/min"),
    ("respiratory_rate", "9279-1", "Respiratory rate", "/min"),
    ("temperature", "8310-5", "Body temperature", "Cel"),
    ("oxygen_saturation", "2708-6", "Oxygen saturation in Arterial blood", "%"),
    ("weight", "29463-7", "Body Weight", "kg"),
    ("height", "8302-2", "Body Height", "cm"),
    ("pain", "72514-3", "Pain severity - 0-10 verbal numeric rating [Score] - Reported", "{score}"),
]
BMI_CODE = ("39156-5", "Body mass index (BMI) [Ratio]", "kg/m2")


def _quantity(value: float, unit: str) -> dict:
    return {"value": value, "unit": unit, "system": UCUM, "code": unit}


def _concept(code: str, display: str) -> dict:
    return {"coding": [{"system": LOINC, "code": code, "display": display}], "text": display}


def _observation(
    patient_id: str,
    category: str,
    effective: datetime,
    now: datetime,
    encounter_id: str | None,
    by: dict,
) -> dict:
    return _without_none(
        {
            "resourceType": "Observation",
            "status": "final",
            "category": [{"coding": [{"system": OBS_CATEGORY, "code": category}]}],
            "subject": ref("Patient", patient_id),
            "encounter": ref("Encounter", encounter_id),
            "effectiveDateTime": iso(effective),
            "issued": iso(now),
            "performer": [by],
        }
    )


def bmi(weight_kg: float, height_cm: float) -> float:
    return round(weight_kg / (height_cm / 100) ** 2, 1)


def build_vitals(
    data: VitalsInput,
    patient_id: str,
    now: datetime,
    latest_height_cm: float | None = None,
    *,
    by: dict,
) -> list[dict]:
    """One Observation per measured value; blood pressure as one panel with two
    components (as Synthea and US Core do). BMI is derived when weight and a
    height (entered now or the latest recorded) are known."""
    effective = data.effective or now
    base = {
        "patient_id": patient_id,
        "effective": effective,
        "now": now,
        "encounter_id": data.encounter_id,
        "by": by,
    }
    observations = []
    if data.systolic is not None:
        panel = _observation(category="vital-signs", **base)
        panel["code"] = _concept("85354-9", "Blood pressure panel with all children optional")
        panel["component"] = [
            {
                "code": _concept("8480-6", "Systolic Blood Pressure"),
                "valueQuantity": _quantity(data.systolic, "mm[Hg]"),
            },
            {
                "code": _concept("8462-4", "Diastolic Blood Pressure"),
                "valueQuantity": _quantity(data.diastolic, "mm[Hg]"),
            },
        ]
        observations.append(panel)
    for field, code, display, unit in VITAL_SIGNS:
        value = getattr(data, field)
        if value is not None:
            obs = _observation(category="vital-signs", **base)
            obs["code"] = _concept(code, display)
            obs["valueQuantity"] = _quantity(value, unit)
            observations.append(obs)
    height = data.height if data.height is not None else latest_height_cm
    if data.weight is not None and height:
        obs = _observation(category="vital-signs", **base)
        obs["code"] = _concept(BMI_CODE[0], BMI_CODE[1])
        obs["valueQuantity"] = _quantity(bmi(data.weight, height), BMI_CODE[2])
        observations.append(obs)
    return observations


def build_lab(data: LabInput, patient_id: str, now: datetime, *, by: dict) -> dict:
    item = catalog.lookup("labs", data.code)
    if item is None:
        raise UnknownCodeError(f"LOINC {data.code} ist nicht im Laborkatalog")
    obs = _observation(patient_id, "laboratory", data.effective or now, now, data.encounter_id, by)
    obs["code"] = _concept(item.code, item.display)
    obs["valueQuantity"] = _quantity(data.value, item.unit or "1")
    return obs


# --- Condition, allergy, medication -----------------------------------------

CONDITION_CLINICAL = "http://terminology.hl7.org/CodeSystem/condition-clinical"
CONDITION_VERIFICATION = "http://terminology.hl7.org/CodeSystem/condition-ver-status"


def _status(system: str, code: str) -> dict:
    return {"coding": [{"system": system, "code": code}]}


def build_condition(data: ConditionInput, patient_id: str, now: datetime, *, by: dict) -> dict:
    return _without_none(
        {
            "resourceType": "Condition",
            "clinicalStatus": _status(CONDITION_CLINICAL, data.clinical_status),
            "verificationStatus": _status(CONDITION_VERIFICATION, "confirmed"),
            "category": [
                {
                    "coding": [
                        {
                            "system": "http://terminology.hl7.org/CodeSystem/condition-category",
                            "code": "encounter-diagnosis",
                            "display": "Encounter Diagnosis",
                        }
                    ]
                }
            ],
            "code": coded(data.condition, "conditions"),
            "subject": ref("Patient", patient_id),
            "encounter": ref("Encounter", data.encounter_id),
            "onsetDateTime": day_start(data.onset) if data.onset else iso(now),
            "abatementDateTime": day_start(data.abatement) if data.abatement else None,
            "recordedDate": iso(now),
            "recorder": by,
            "note": [{"text": data.note}] if data.note else None,
        }
    )


def build_allergy(data: AllergyInput, patient_id: str, now: datetime, *, by: dict) -> dict:
    reaction = None
    if data.reaction:
        reaction = [
            _without_none({"manifestation": [{"text": data.reaction}], "severity": data.severity})
        ]
    return _without_none(
        {
            "resourceType": "AllergyIntolerance",
            "clinicalStatus": _status(
                "http://terminology.hl7.org/CodeSystem/allergyintolerance-clinical", "active"
            ),
            "verificationStatus": _status(
                "http://terminology.hl7.org/CodeSystem/allergyintolerance-verification", "confirmed"
            ),
            "type": "allergy",
            "category": [data.category],
            "criticality": data.criticality,
            "code": coded(data.substance, "allergies"),
            "patient": ref("Patient", patient_id),
            "recordedDate": iso(now),
            "recorder": by,
            "reaction": reaction,
        }
    )


def build_medication(
    data: MedicationInput,
    patient_id: str,
    now: datetime,
    reason_display: str | None = None,
    *,
    by: dict,
) -> dict:
    """reason_display: name of the linked diagnosis, stored with the reference
    so readers can show the indication without an extra lookup."""
    reason = ref("Condition", data.reason_condition_id)
    if reason and reason_display:
        reason["display"] = reason_display
    return _without_none(
        {
            "resourceType": "MedicationRequest",
            "status": "active",
            "intent": "order",
            "medicationCodeableConcept": coded(data.medication, "medications"),
            "subject": ref("Patient", patient_id),
            "encounter": ref("Encounter", data.encounter_id),
            "authoredOn": day_start(data.start) if data.start else iso(now),
            "requester": by,
            "reasonReference": [reason] if reason else None,
            "reasonCode": [{"text": data.reason_text}]
            if data.reason_text and not data.reason_condition_id
            else None,
            "dosageInstruction": [{"text": data.dosage}],
        }
    )


# --- Care plan, note ---------------------------------------------------------


def build_careplan(data: CarePlanInput, patient_id: str, now: datetime, *, by: dict) -> dict:
    period = _without_none(
        {
            "start": day_start(data.start) if data.start else iso(now),
            "end": day_start(data.end) if data.end else None,
        }
    )
    return _without_none(
        {
            "resourceType": "CarePlan",
            "status": "active",
            "intent": "plan",
            "title": data.title,
            "description": data.description,
            "subject": ref("Patient", patient_id),
            "period": period,
            "created": iso(now),
            "author": by,
            "addresses": [ref("Condition", cid) for cid in data.condition_ids] or None,
            "activity": [
                {
                    "detail": {
                        "code": coded(activity, "careplan_activities"),
                        "status": "not-started",
                    }
                }
                for activity in data.activities
            ]
            or None,
        }
    )


# LOINC document types for notes
NOTE_TYPES = {
    "progress": ("11506-3", "Progress note"),
    "consult": ("11488-4", "Consult note"),
    "discharge": ("18842-5", "Discharge summary"),
    "procedure": ("28570-0", "Procedure note"),
}


def build_note(data: NoteInput, patient_id: str, now: datetime, *, by: dict) -> dict:
    code, display = NOTE_TYPES[data.kind]
    return _without_none(
        {
            "resourceType": "DocumentReference",
            "status": "current",
            "type": _concept(code, display),
            "category": [
                {
                    "coding": [
                        {
                            "system": "http://hl7.org/fhir/us/core/CodeSystem/us-core-documentreference-category",
                            "code": "clinical-note",
                            "display": "Clinical Note",
                        }
                    ]
                }
            ],
            "subject": ref("Patient", patient_id),
            "date": iso(now),
            "author": [by],
            "description": data.title,
            "content": [
                {
                    "attachment": {
                        "contentType": "text/plain; charset=utf-8",
                        "data": base64.b64encode(data.text.encode("utf-8")).decode("ascii"),
                        "title": data.title,
                        "creation": iso(now),
                    }
                }
            ],
            "context": {"encounter": [ref("Encounter", data.encounter_id)]}
            if data.encounter_id
            else None,
        }
    )
