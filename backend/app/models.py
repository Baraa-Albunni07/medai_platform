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
    age: int | None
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
    language_code: str | None  # BCP-47, e.g. "de" or "en-US"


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


class SeriesValue(BaseModel):
    observation_id: str
    date: datetime
    value: float


class ObservationSeries(BaseModel):
    """All numeric results of one measurement (one LOINC code), oldest first.

    Used for lab results and vital signs. Multi-part observations such as a
    blood pressure panel are split into one series per component
    (systolic, diastolic), each pointing back to the panel's observation id.
    """

    code: Coding
    display: str
    unit: str | None
    values: list[SeriesValue]
    latest: SeriesValue


class Medication(BaseModel):
    id: str
    code: Coding
    display: str
    status: str | None
    authored_on: datetime | None
    requester: str | None
    reason: str | None
    dosage: str | None


class Allergy(BaseModel):
    id: str
    code: Coding
    display: str
    type: str | None  # "allergy" | "intolerance"
    categories: list[str]  # e.g. "food", "medication", "environment"
    criticality: str | None  # "low" | "high" | "unable-to-assess"
    clinical_status: str | None
    verification_status: str | None
    recorded: datetime | None
    reactions: list[str]  # manifestations, e.g. "Hives"
    severity: str | None  # most severe reaction: "mild" | "moderate" | "severe"


class Encounter(BaseModel):
    id: str
    class_code: str | None  # v3 ActCode: AMB, IMP, EMER, ...
    type: str | None
    reason: str | None
    status: str | None
    start: datetime | None
    end: datetime | None
    practitioner: str | None
    location: str | None


class CarePlanActivity(BaseModel):
    code: Coding
    display: str
    status: str | None


class CarePlan(BaseModel):
    id: str
    title: str
    description: str | None
    status: str | None
    start: datetime | None
    end: datetime | None
    author: str | None
    activities: list[CarePlanActivity]
    addresses: list[str]  # Condition ids the plan treats


class Note(BaseModel):
    id: str
    title: str
    type: str | None
    status: str | None
    date: datetime | None
    author: str | None
    encounter_id: str | None
    text: str | None


class Created(BaseModel):
    """Response of a create: the new resource's id(s)."""

    id: str
    ids: list[str] = []


class ImagingSeries(BaseModel):
    uid: str | None
    modality: str | None  # DICOM modality code, e.g. "MR", "CT", "DX"
    description: str | None
    instances: int | None
    body_site: str | None


class ImagingStudy(BaseModel):
    id: str
    study_uid: str | None  # DICOM Study Instance UID (without "urn:oid:")
    status: str | None
    started: datetime | None
    description: str | None
    modalities: list[str]
    number_of_series: int | None
    number_of_instances: int | None
    location: str | None
    note: str | None
    # True if the images are in the MedAI archive (Orthanc) and can be opened in
    # the viewer. Synthea's own ImagingStudy entries are metadata only.
    viewable: bool
    series: list[ImagingSeries]


class Me(BaseModel):
    """The logged-in user and the documentation areas their role may write."""

    username: str
    name: str
    roles: list[str]
    role_label: str
    practitioner_id: str
    may_write: dict[str, bool]


class ReportResult(BaseModel):
    """One result of a diagnostic report, e.g. the sodium value of a panel."""

    observation_id: str
    code: Coding
    display: str
    value: float | None
    #: Non-numeric results, e.g. "Not detected" for a PCR test
    value_text: str | None
    unit: str | None


class Report(BaseModel):
    """A diagnostic report (for now: laboratory panels) with its results."""

    id: str
    code: Coding
    display: str
    category: str | None
    status: str | None
    effective: datetime | None
    issued: datetime | None
    performer: str | None
    results: list[ReportResult]


class EcgFinding(BaseModel):
    """A statement of the ECG report (PTB-XL: SCP-ECG code with description)."""

    code: str
    display: str


class Ecg(BaseModel):
    """A 12-lead ECG recording with its written report (without the samples)."""

    id: str  # FHIR Observation id
    recorded: datetime | None
    report_id: str | None
    conclusion: str | None  # the report text as written
    performer: str | None
    findings: list[EcgFinding]
    note: str | None  # e.g. the demo-assignment notice
    source_id: str | None  # id in the source dataset (PTB-XL ecg_id)


class EcgLead(BaseModel):
    name: str  # I, II, III, aVR, aVL, aVF, V1-V6
    samples: list[int]  # raw values; value in mV = origin + sample * factor


class EcgDetail(Ecg):
    sampling_rate: float  # Hz
    origin: float  # mV
    factor: float  # mV per raw unit
    leads: list[EcgLead]


class EcgAnalysisFinding(BaseModel):
    """One of the six findings of the K1 model."""

    code: str  # model label, e.g. "AF"
    label: str  # German name
    snomed: str | None
    probability: float
    threshold: float  # chosen by the model's authors
    positive: bool  # probability > threshold


class EcgRhythm(BaseModel):
    """Measured by code from the R peaks, not by the model."""

    heart_rate: float | None
    rr_variation: float | None
    beats: int
    r_peaks: list[float]  # seconds
    rr_ms: list[float]


class EcgLeadDrop(BaseModel):
    lead: str
    drop: float


class EcgEvidence(BaseModel):
    """Occlusion analysis for one finding (positive drop: the part supported it)."""

    code: str
    leads: list[EcgLeadDrop]  # I, II, III, aVR, aVL, aVF, V1-V6
    segment_seconds: float
    segments: list[list[float]]  # per lead (same order), one value per segment


class EcgAnalysis(BaseModel):
    """An AI analysis of an ECG (K1), stored as a DiagnosticReport; status
    "preliminary" until a doctor releases it ("final")."""

    id: str  # DiagnosticReport id
    ecg_id: str | None
    status: str
    created: datetime | None
    conclusion: str | None
    model: str | None
    model_version: str | None
    model_citation: str | None
    model_weights: str | None
    requested_by: str | None
    released_by: str | None
    released_at: datetime | None
    findings: list[EcgAnalysisFinding]
    rhythm: EcgRhythm | None
    hints: list[str]
    evidence: list[EcgEvidence]


class ExplanationFact(BaseModel):
    """A value the explanation relies on, with the flag computed by the module."""

    id: str
    source: str
    #: Name in the explanation's language; name_de the German one
    name: str
    name_de: str | None = None
    value: str
    reference_range: str | None
    flag: str
    flag_text: str


class ExplanationSentence(BaseModel):
    text: str
    #: The checked German sentence it was translated from (same as text in German)
    text_de: str | None = None
    #: Fact ids the sentence is about; empty for the fixed opening/closing sentences
    facts: list[str]
    origin: str  # "model" or "system"


class Explanation(BaseModel):
    """A plain-language explanation of a report for the patient (P1).

    status "preliminary" until a doctor releases it ("final").
    """

    id: str
    report_id: str | None
    title: str
    status: str
    created: datetime | None
    model: str | None
    model_version: str | None
    requested_by: str | None
    released_by: str | None
    released_at: datetime | None
    language: str | None
    #: Title in German (for the doctor), title in the explanation's language
    title_de: str | None = None
    reference_source: str | None
    facts: list[ExplanationFact]
    sentences: list[ExplanationSentence]
    removed_sentences: int
