"""API response models.

Deliberately flatter than FHIR: the frontend gets exactly the fields it shows,
without having to understand FHIR. Every item keeps its FHIR id so the source
resource can always be traced.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel


class Coding(BaseModel):
    system: str | None = None
    code: str | None = None
    display: str | None = None


class PatientSummary(BaseModel):
    id: str
    name: str
    given: list[str]
    family: str | None
    gender: str | None
    birth_date: date | None
    deceased: bool
    mrn: str | None  # medical record number


class Address(BaseModel):
    line: list[str]
    city: str | None
    state: str | None
    postal_code: str | None
    country: str | None


class PatientDetail(PatientSummary):
    age: int | None
    phone: str | None
    address: Address | None
    marital_status: str | None
    language: str | None


class PatientPage(BaseModel):
    items: list[PatientSummary]
    total: int
    page: int
    page_size: int


class Condition(BaseModel):
    id: str
    code: Coding
    display: str
    # SNOMED semantic tag from the display, e.g. "disorder" or "finding".
    # Lets the UI separate diseases from social findings like "Stress (finding)".
    kind: str | None
    clinical_status: str | None
    verification_status: str | None
    onset: datetime | None
    abatement: datetime | None


class LabValue(BaseModel):
    observation_id: str
    date: datetime
    value: float


class LabSeries(BaseModel):
    """All numeric results of one lab test (one LOINC code), oldest first."""

    code: Coding
    display: str
    unit: str | None
    values: list[LabValue]
    latest: LabValue


class Medication(BaseModel):
    id: str
    code: Coding
    display: str
    status: str | None
    authored_on: datetime | None
    requester: str | None
    reason: str | None
    dosage: str | None
