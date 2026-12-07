"""Translate FHIR R4 resources into the API models.

Pure functions without I/O, so they are easy to unit test.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, datetime

from app.fhir_client import FhirResource
from app.models import (
    Address,
    Coding,
    Condition,
    LabSeries,
    LabValue,
    Medication,
    PatientDetail,
    PatientSummary,
)

# "Prediabetes (finding)" -> "finding"
_SEMANTIC_TAG = re.compile(r"\(([a-z ]+)\)\s*$")
_MRN_TYPE = "MR"


# --- generic helpers -------------------------------------------------------


def first_coding(concept: FhirResource | None) -> Coding:
    codings = (concept or {}).get("coding") or [{}]
    c = codings[0]
    return Coding(system=c.get("system"), code=c.get("code"), display=c.get("display"))


def concept_text(concept: FhirResource | None) -> str | None:
    """Human-readable text of a CodeableConcept: its text, else the first display."""
    if not concept:
        return None
    return concept.get("text") or first_coding(concept).display or first_coding(concept).code


def status_code(concept: FhirResource | None) -> str | None:
    return first_coding(concept).code if concept else None


def parse_datetime(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def parse_date(value: str | None) -> date | None:
    return date.fromisoformat(value[:10]) if value else None


# --- Patient ---------------------------------------------------------------


def _official_name(patient: FhirResource) -> FhirResource:
    names = patient.get("name") or [{}]
    return next((n for n in names if n.get("use") == "official"), names[0])


def to_patient_summary(patient: FhirResource) -> PatientSummary:
    name = _official_name(patient)
    given = name.get("given", [])
    family = name.get("family")
    display = name.get("text") or " ".join([*given, family or ""]).strip() or "(no name)"
    mrn = next(
        (
            ident.get("value")
            for ident in patient.get("identifier", [])
            if first_coding(ident.get("type")).code == _MRN_TYPE
        ),
        None,
    )
    return PatientSummary(
        id=patient["id"],
        name=display,
        given=given,
        family=family,
        gender=patient.get("gender"),
        birth_date=parse_date(patient.get("birthDate")),
        deceased=bool(patient.get("deceasedBoolean") or patient.get("deceasedDateTime")),
        mrn=mrn,
    )


def age_on(birth_date: date | None, today: date) -> int | None:
    if birth_date is None:
        return None
    had_birthday = (today.month, today.day) >= (birth_date.month, birth_date.day)
    return today.year - birth_date.year - (0 if had_birthday else 1)


def to_patient_detail(patient: FhirResource, today: date) -> PatientDetail:
    summary = to_patient_summary(patient)
    phone = next(
        (t.get("value") for t in patient.get("telecom", []) if t.get("system") == "phone"),
        None,
    )
    raw_address = (patient.get("address") or [None])[0]
    address = (
        Address(
            line=raw_address.get("line", []),
            city=raw_address.get("city"),
            state=raw_address.get("state"),
            postal_code=raw_address.get("postalCode"),
            country=raw_address.get("country"),
        )
        if raw_address
        else None
    )
    communication = (patient.get("communication") or [{}])[0]
    return PatientDetail(
        **summary.model_dump(),
        age=age_on(summary.birth_date, today),
        phone=phone,
        address=address,
        marital_status=concept_text(patient.get("maritalStatus")),
        language=concept_text(communication.get("language")),
    )


# --- Condition -------------------------------------------------------------


def to_condition(condition: FhirResource) -> Condition:
    code = first_coding(condition.get("code"))
    display = concept_text(condition.get("code")) or "(unknown condition)"
    tag = _SEMANTIC_TAG.search(code.display or display)
    return Condition(
        id=condition["id"],
        code=code,
        display=display,
        kind=tag.group(1) if tag else None,
        clinical_status=status_code(condition.get("clinicalStatus")),
        verification_status=status_code(condition.get("verificationStatus")),
        onset=parse_datetime(condition.get("onsetDateTime")),
        abatement=parse_datetime(condition.get("abatementDateTime")),
    )


def sort_newest_first(items: list, key: str) -> list:
    """Sort by a datetime attribute, newest first; items without a date go last."""
    dated = sorted((i for i in items if getattr(i, key)), key=lambda i: getattr(i, key))
    return [*reversed(dated), *(i for i in items if not getattr(i, key))]


# --- Observation (labs) ----------------------------------------------------


def to_lab_series(observations: list[FhirResource]) -> list[LabSeries]:
    """Group numeric lab observations by test code into time series.

    Observations without a numeric valueQuantity (e.g. coded urine results)
    are skipped: they cannot be drawn as a curve.
    """
    groups: dict[tuple[str | None, str | None], list[FhirResource]] = defaultdict(list)
    for obs in observations:
        quantity = obs.get("valueQuantity") or {}
        when = obs.get("effectiveDateTime") or obs.get("issued")
        if isinstance(quantity.get("value"), int | float) and when:
            code = first_coding(obs.get("code"))
            groups[(code.system, code.code)].append(obs)

    series = []
    for group in groups.values():
        values = sorted(
            (
                LabValue(
                    observation_id=obs["id"],
                    date=parse_datetime(obs.get("effectiveDateTime") or obs.get("issued")),
                    value=float(obs["valueQuantity"]["value"]),
                )
                for obs in group
            ),
            key=lambda v: v.date,
        )
        first = group[0]
        series.append(
            LabSeries(
                code=first_coding(first.get("code")),
                display=concept_text(first.get("code")) or "(unknown test)",
                unit=first["valueQuantity"].get("unit") or first["valueQuantity"].get("code"),
                values=values,
                latest=values[-1],
            )
        )
    return sorted(series, key=lambda s: s.display.lower())


# --- MedicationRequest -----------------------------------------------------


def to_medication(request: FhirResource) -> Medication:
    concept = request.get("medicationCodeableConcept")
    if concept is None and "medicationReference" in request:
        # Medication as separate resource: use the reference's display text.
        concept = {"text": request["medicationReference"].get("display")}
    reason = (request.get("reasonReference") or request.get("reasonCode") or [None])[0]
    dosage = (request.get("dosageInstruction") or [{}])[0]
    return Medication(
        id=request["id"],
        code=first_coding(concept),
        display=concept_text(concept) or "(unknown medication)",
        status=request.get("status"),
        authored_on=parse_datetime(request.get("authoredOn")),
        requester=(request.get("requester") or {}).get("display"),
        reason=(reason.get("display") or concept_text(reason)) if reason else None,
        dosage=dosage.get("text"),
    )
