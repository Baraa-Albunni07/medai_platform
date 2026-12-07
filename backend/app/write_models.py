"""Input models for documentation (write) endpoints.

Validation happens here, before anything reaches the FHIR server: required
fields, allowed codes, and plausibility ranges for measurements. Ranges are
deliberately wide (they catch typos such as 1200 instead of 120, not
clinical abnormalities: abnormal values must still be recordable).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Strict(BaseModel):
    # Unknown fields are an error, not silently dropped: a typo in a field
    # name must not lose clinical data.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CodedText(Strict):
    """A catalog code (preferred) or free text when no code fits."""

    code: str | None = Field(None, max_length=64)
    text: str = Field(min_length=1, max_length=300)


# --- Patient -----------------------------------------------------------------

Gender = Literal["male", "female", "other", "unknown"]
# HL7 v3 MaritalStatus (subset)
MaritalStatus = Literal["S", "M", "D", "W", "T", "UNK"]


class PatientInput(Strict):
    family: str = Field(min_length=1, max_length=100)
    given: str = Field(
        min_length=1, max_length=150, description="Vornamen, durch Leerzeichen getrennt"
    )
    gender: Gender
    birth_date: date
    phone: str | None = Field(None, max_length=40)
    address_line: str | None = Field(None, max_length=200)
    postal_code: str | None = Field(None, max_length=20)
    city: str | None = Field(None, max_length=100)
    country: str | None = Field("DE", max_length=60)
    language: str | None = Field("de", pattern=r"^[a-z]{2,3}(-[A-Z]{2})?$")
    marital_status: MaritalStatus | None = None

    @field_validator("birth_date")
    @classmethod
    def not_in_future(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("Geburtsdatum liegt in der Zukunft")
        if value.year < 1890:
            raise ValueError("Geburtsdatum unplausibel")
        return value


# --- Encounter ---------------------------------------------------------------


class EncounterInput(Strict):
    class_code: Literal["AMB", "IMP", "EMER"]
    type: CodedText | None = None
    reason: CodedText | None = None
    start: datetime | None = None


# --- Observations ------------------------------------------------------------


class VitalsInput(Strict):
    effective: datetime | None = None
    encounter_id: str | None = Field(None, pattern=r"^[A-Za-z0-9\-.]{1,64}$")
    systolic: float | None = Field(None, ge=40, le=300)
    diastolic: float | None = Field(None, ge=20, le=200)
    heart_rate: float | None = Field(None, ge=20, le=300)
    respiratory_rate: float | None = Field(None, ge=4, le=80)
    temperature: float | None = Field(None, ge=25, le=45)
    oxygen_saturation: float | None = Field(None, ge=50, le=100)
    weight: float | None = Field(None, ge=0.3, le=400)
    height: float | None = Field(None, ge=30, le=260)
    pain: int | None = Field(None, ge=0, le=10)

    @model_validator(mode="after")
    def consistent(self) -> VitalsInput:
        values = [
            self.systolic, self.diastolic, self.heart_rate, self.respiratory_rate,
            self.temperature, self.oxygen_saturation, self.weight, self.height, self.pain,
        ]  # fmt: skip
        if all(v is None for v in values):
            raise ValueError("Mindestens einen Messwert angeben")
        if (self.systolic is None) != (self.diastolic is None):
            raise ValueError("Blutdruck: systolischen und diastolischen Wert angeben")
        if self.systolic is not None and self.systolic <= self.diastolic:
            raise ValueError("Blutdruck: systolisch muss größer als diastolisch sein")
        return self


class LabInput(Strict):
    code: str = Field(min_length=1, max_length=20, description="LOINC-Code aus dem Laborkatalog")
    value: float
    effective: datetime | None = None
    encounter_id: str | None = Field(None, pattern=r"^[A-Za-z0-9\-.]{1,64}$")


# --- Condition, allergy, medication -----------------------------------------


class ConditionInput(Strict):
    condition: CodedText
    clinical_status: Literal["active", "resolved"] = "active"
    onset: date | None = None
    abatement: date | None = None
    note: str | None = Field(None, max_length=2000)
    encounter_id: str | None = Field(None, pattern=r"^[A-Za-z0-9\-.]{1,64}$")

    @model_validator(mode="after")
    def dates_in_order(self) -> ConditionInput:
        if self.onset and self.abatement and self.abatement < self.onset:
            raise ValueError("Ende liegt vor dem Beginn")
        return self


class AllergyInput(Strict):
    substance: CodedText
    category: Literal["food", "medication", "environment", "biologic"]
    criticality: Literal["low", "high", "unable-to-assess"] = "low"
    reaction: str | None = Field(None, max_length=300)
    severity: Literal["mild", "moderate", "severe"] | None = None


class MedicationInput(Strict):
    medication: CodedText
    dosage: str = Field(min_length=1, max_length=300, description='z. B. "1-0-1 nach dem Essen"')
    reason_condition_id: str | None = Field(None, pattern=r"^[A-Za-z0-9\-.]{1,64}$")
    reason_text: str | None = Field(None, max_length=300)
    start: date | None = None
    encounter_id: str | None = Field(None, pattern=r"^[A-Za-z0-9\-.]{1,64}$")


# --- Care plan, note ---------------------------------------------------------


class CarePlanInput(Strict):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(None, max_length=4000)
    activities: list[CodedText] = Field(default_factory=list, max_length=30)
    start: date | None = None
    end: date | None = None
    condition_ids: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def dates_in_order(self) -> CarePlanInput:
        if self.start and self.end and self.end < self.start:
            raise ValueError("Ende liegt vor dem Beginn")
        return self


NoteKind = Literal["progress", "consult", "discharge", "procedure"]


class NoteInput(Strict):
    title: str = Field(min_length=1, max_length=200)
    kind: NoteKind = "progress"
    text: str = Field(min_length=1, max_length=20000)
    encounter_id: str | None = Field(None, pattern=r"^[A-Za-z0-9\-.]{1,64}$")


# --- Status changes ----------------------------------------------------------


class StatusChange(Strict):
    """Generic status change; allowed values depend on the resource type."""

    status: str = Field(min_length=1, max_length=40)
    effective_date: date | None = None  # e.g. end of a diagnosis or discharge date
