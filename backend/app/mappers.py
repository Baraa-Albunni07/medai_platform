"""Translate FHIR R4 resources into the API models.

Pure functions without I/O, so they are easy to unit test.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
from collections import defaultdict
from datetime import UTC, date, datetime

from app.fhir_client import FhirResource
from app.models import (
    Address,
    Allergy,
    CarePlan,
    CarePlanActivity,
    Coding,
    Condition,
    Ecg,
    EcgAnalysis,
    EcgAnalysisFinding,
    EcgDetail,
    EcgEvidence,
    EcgFinding,
    EcgLead,
    EcgRhythm,
    Encounter,
    Explanation,
    ExplanationFact,
    ExplanationSentence,
    ImagingSeries,
    ImagingStudy,
    Medication,
    Note,
    ObservationSeries,
    PatientDetail,
    PatientSummary,
    Report,
    ReportResult,
    SeriesValue,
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
    """FHIR dateTime as aware datetime. Values without a time zone (e.g. a bare
    date "2013-06-28") are read as UTC, so all values compare and sort together."""
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def parse_date(value: str | None) -> date | None:
    return date.fromisoformat(value[:10]) if value else None


# --- Patient ---------------------------------------------------------------


def _official_name(patient: FhirResource) -> FhirResource:
    names = patient.get("name") or [{}]
    return next((n for n in names if n.get("use") == "official"), names[0])


def to_patient_summary(patient: FhirResource, today: date) -> PatientSummary:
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
    birth_date = parse_date(patient.get("birthDate"))
    return PatientSummary(
        id=patient["id"],
        name=display,
        given=given,
        family=family,
        gender=patient.get("gender"),
        birth_date=birth_date,
        age=age_on(birth_date, today),
        deceased=bool(patient.get("deceasedBoolean") or patient.get("deceasedDateTime")),
        mrn=mrn,
    )


def age_on(birth_date: date | None, today: date) -> int | None:
    if birth_date is None:
        return None
    had_birthday = (today.month, today.day) >= (birth_date.month, birth_date.day)
    return today.year - birth_date.year - (0 if had_birthday else 1)


def to_patient_detail(patient: FhirResource, today: date) -> PatientDetail:
    summary = to_patient_summary(patient, today)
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
        phone=phone,
        address=address,
        marital_status=concept_text(patient.get("maritalStatus")),
        language=concept_text(communication.get("language")),
        language_code=first_coding(communication.get("language")).code,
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


# --- Observation (labs, vital signs) --------------------------------------


def _numeric_parts(obs: FhirResource) -> list[tuple[FhirResource, FhirResource]]:
    """(code, valueQuantity) pairs of an observation.

    A plain observation yields one pair. A panel such as blood pressure
    (LOINC 85354-9) carries its values in components and yields one pair per
    component (systolic 8480-6, diastolic 8462-4).
    """
    if "component" in obs:
        return [
            (component.get("code"), component["valueQuantity"])
            for component in obs["component"]
            if isinstance((component.get("valueQuantity") or {}).get("value"), int | float)
        ]
    quantity = obs.get("valueQuantity") or {}
    if isinstance(quantity.get("value"), int | float):
        return [(obs.get("code"), quantity)]
    return []


def to_observation_series(observations: list[FhirResource]) -> list[ObservationSeries]:
    """Group numeric observations by code into time series, oldest value first.

    Observations without a numeric value (e.g. coded urine results) are
    skipped: they cannot be drawn as a curve.
    """
    groups: dict[tuple[str | None, str | None], list[tuple[FhirResource, SeriesValue]]] = (
        defaultdict(list)
    )
    for obs in observations:
        when = parse_datetime(obs.get("effectiveDateTime") or obs.get("issued"))
        if when is None:
            continue
        for concept, quantity in _numeric_parts(obs):
            code = first_coding(concept)
            value = SeriesValue(observation_id=obs["id"], date=when, value=float(quantity["value"]))
            groups[(code.system, code.code)].append(((concept, quantity), value))

    series = []
    for entries in groups.values():
        (concept, quantity), _ = entries[0]
        values = sorted((value for _, value in entries), key=lambda v: v.date)
        series.append(
            ObservationSeries(
                code=first_coding(concept),
                display=concept_text(concept) or "(unknown measurement)",
                unit=quantity.get("unit") or quantity.get("code"),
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


# --- AllergyIntolerance ----------------------------------------------------

_SEVERITY_RANK = {"mild": 1, "moderate": 2, "severe": 3}


def to_allergy(allergy: FhirResource) -> Allergy:
    reactions = allergy.get("reaction", [])
    manifestations = [
        concept_text(m) for r in reactions for m in r.get("manifestation", []) if concept_text(m)
    ]
    severities = [r["severity"] for r in reactions if r.get("severity") in _SEVERITY_RANK]
    return Allergy(
        id=allergy["id"],
        code=first_coding(allergy.get("code")),
        display=concept_text(allergy.get("code")) or "(unknown allergy)",
        type=allergy.get("type"),
        categories=allergy.get("category", []),
        criticality=allergy.get("criticality"),
        clinical_status=status_code(allergy.get("clinicalStatus")),
        verification_status=status_code(allergy.get("verificationStatus")),
        recorded=parse_datetime(allergy.get("recordedDate")),
        reactions=list(dict.fromkeys(manifestations)),  # unique, order kept
        severity=max(severities, key=_SEVERITY_RANK.get) if severities else None,
    )


# --- Encounter -------------------------------------------------------------


def to_encounter(encounter: FhirResource) -> Encounter:
    period = encounter.get("period") or {}
    reason_code = (encounter.get("reasonCode") or [None])[0]
    reason_ref = (encounter.get("reasonReference") or [None])[0]
    participant = (encounter.get("participant") or [{}])[0]
    location = (encounter.get("location") or [{}])[0].get("location") or {}
    return Encounter(
        id=encounter["id"],
        class_code=(encounter.get("class") or {}).get("code"),
        type=concept_text((encounter.get("type") or [None])[0]),
        reason=concept_text(reason_code) or (reason_ref or {}).get("display"),
        status=encounter.get("status"),
        start=parse_datetime(period.get("start")),
        end=parse_datetime(period.get("end")),
        practitioner=(participant.get("individual") or {}).get("display"),
        location=location.get("display") or (encounter.get("serviceProvider") or {}).get("display"),
    )


# --- CarePlan --------------------------------------------------------------


def to_careplan(plan: FhirResource) -> CarePlan:
    period = plan.get("period") or {}
    categories = plan.get("category") or []
    # Synthea plans have no title; their second category names the plan.
    title = plan.get("title") or next(
        (concept_text(c) for c in reversed(categories) if c.get("text")), None
    )
    activities = []
    for activity in plan.get("activity", []):
        detail = activity.get("detail") or {}
        activities.append(
            CarePlanActivity(
                code=first_coding(detail.get("code")),
                display=concept_text(detail.get("code")) or "(Maßnahme)",
                status=detail.get("status"),
            )
        )
    return CarePlan(
        id=plan["id"],
        title=title or "Behandlungsplan",
        description=plan.get("description"),
        status=plan.get("status"),
        start=parse_datetime(period.get("start")),
        end=parse_datetime(period.get("end")),
        author=(plan.get("author") or {}).get("display"),
        activities=activities,
        addresses=[
            a["reference"].split("/")[-1] for a in plan.get("addresses", []) if a.get("reference")
        ],
    )


# --- DocumentReference -----------------------------------------------------


def _attachment_text(attachment: FhirResource) -> str | None:
    data = attachment.get("data")
    if not data or not str(attachment.get("contentType", "")).startswith("text/"):
        return None
    try:
        return base64.b64decode(data).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        return None


def to_note(document: FhirResource) -> Note:
    attachment = ((document.get("content") or [{}])[0]).get("attachment") or {}
    encounter = ((document.get("context") or {}).get("encounter") or [{}])[0]
    note_type = concept_text(document.get("type"))
    return Note(
        id=document["id"],
        title=document.get("description") or attachment.get("title") or note_type or "Notiz",
        type=note_type,
        status=document.get("status"),
        date=parse_datetime(document.get("date")),
        author=((document.get("author") or [{}])[0]).get("display"),
        encounter_id=(encounter.get("reference") or "").split("/")[-1] or None,
        text=_attachment_text(attachment),
    )


# --- ImagingStudy ----------------------------------------------------------

# FHIR Endpoint of the MedAI imaging archive, created by data/imaging/import_imaging.py.
ARCHIVE_ENDPOINT = "Endpoint/medai-orthanc-dicomweb"


def to_imaging_study(study: FhirResource) -> ImagingStudy:
    study_uid = next(
        (
            ident["value"].removeprefix("urn:oid:")
            for ident in study.get("identifier", [])
            if str(ident.get("value", "")).startswith("urn:oid:")
        ),
        None,
    )
    series = [
        ImagingSeries(
            uid=s.get("uid"),
            modality=(s.get("modality") or {}).get("code"),
            description=s.get("description"),
            instances=s.get("numberOfInstances"),
            body_site=(s.get("bodySite") or {}).get("display"),
        )
        for s in study.get("series", [])
    ]
    modalities = [m.get("code") for m in study.get("modality", []) if m.get("code")] or [
        s.modality for s in series if s.modality
    ]
    procedure = concept_text((study.get("procedureCode") or [None])[0])
    return ImagingStudy(
        id=study["id"],
        study_uid=study_uid,
        status=study.get("status"),
        started=parse_datetime(study.get("started")),
        description=study.get("description") or procedure,
        modalities=list(dict.fromkeys(modalities)),
        number_of_series=study.get("numberOfSeries"),
        number_of_instances=study.get("numberOfInstances"),
        location=(study.get("location") or {}).get("display"),
        note=((study.get("note") or [{}])[0]).get("text"),
        viewable=any(e.get("reference") == ARCHIVE_ENDPOINT for e in study.get("endpoint", [])),
        series=series,
    )


# --- DiagnosticReport --------------------------------------------------------


def to_report_result(obs: FhirResource) -> ReportResult:
    quantity = obs.get("valueQuantity") or {}
    value = quantity.get("value")
    numeric = isinstance(value, int | float)
    text = None
    if not numeric:
        text = concept_text(obs.get("valueCodeableConcept")) or obs.get("valueString")
    coding = first_coding(obs.get("code"))
    return ReportResult(
        observation_id=obs["id"],
        code=coding,
        display=concept_text(obs.get("code")) or coding.display or coding.code or "?",
        value=float(value) if numeric else None,
        value_text=text,
        unit=quantity.get("unit") if numeric else None,
    )


def to_report(report: FhirResource, observations: dict[str, FhirResource]) -> Report:
    """A report with its results, in the order the report lists them.

    observations: result resources by id (from _include). Missing ones, and
    results marked entered-in-error, are left out.
    """
    results = []
    for ref in report.get("result") or []:
        obs = observations.get((ref.get("reference") or "").removeprefix("Observation/"))
        if obs is not None and obs.get("status") != "entered-in-error":
            results.append(to_report_result(obs))
    coding = first_coding(report.get("code"))
    category = first_coding((report.get("category") or [None])[0])
    performer = (report.get("performer") or [{}])[0].get("display")
    return Report(
        id=report["id"],
        code=coding,
        display=concept_text(report.get("code")) or coding.display or "?",
        category=category.code,
        status=report.get("status"),
        effective=parse_datetime(report.get("effectiveDateTime")),
        issued=parse_datetime(report.get("issued")),
        performer=performer,
        results=results,
    )


# --- Patient explanations (P1, DocumentReference) ---------------------------

EXPLANATION_CATEGORY = ("urn:medai:document-category", "patient-explanation")
EXPLANATION_STRUCTURE = "application/vnd.medai.p1-explanation+json"
RELEASED_AT = "urn:medai:fhir:extension:released-at"


def is_explanation(document: FhirResource) -> bool:
    return any(
        (coding.get("system"), coding.get("code")) == EXPLANATION_CATEGORY
        for category in document.get("category") or []
        for coding in category.get("coding") or []
    )


def _explanation_structure(document: FhirResource) -> dict:
    for content in document.get("content") or []:
        attachment = content.get("attachment") or {}
        if (attachment.get("contentType") or "").startswith(EXPLANATION_STRUCTURE):
            try:
                return json.loads(base64.b64decode(attachment.get("data") or ""))
            except (binascii.Error, ValueError):
                return {}
    return {}


def to_explanation(document: FhirResource) -> Explanation:
    data = _explanation_structure(document)
    related = ((document.get("context") or {}).get("related") or [{}])[0]
    released_at = next(
        (
            e.get("valueDateTime")
            for e in document.get("extension") or []
            if e.get("url") == RELEASED_AT
        ),
        None,
    )
    model = data.get("model") or {}
    return Explanation(
        id=document["id"],
        report_id=(related.get("reference") or "").removeprefix("DiagnosticReport/") or None,
        title=data.get("title")
        or (document.get("description") or "Erklärung").removeprefix("Erklärung für Patienten: "),
        title_de=data.get("title_de"),
        status=document.get("docStatus") or "preliminary",
        created=parse_datetime(document.get("date")),
        model=model.get("name"),
        model_version=model.get("version"),
        requested_by=(data.get("requested_by") or {}).get("display"),
        released_by=((document.get("authenticator") or {}).get("display")),
        released_at=parse_datetime(released_at),
        language=data.get("language"),
        reference_source=data.get("reference_source"),
        facts=[
            ExplanationFact(**{k: f.get(k) for k in ExplanationFact.model_fields})
            for f in data.get("facts") or []
        ],
        sentences=[
            ExplanationSentence(
                text=s.get("text", ""),
                text_de=s.get("text_de") or s.get("text", ""),
                facts=s.get("facts") or [],
                origin=s.get("origin", "model"),
            )
            for s in data.get("sentences") or []
        ],
        removed_sentences=len(data.get("removed") or []),
    )


# --- ECG (12-lead Observation with SampledData, report as DiagnosticReport) ---

ECG_SOURCE_SYSTEM = "https://doi.org/10.13026/kfzx-aw45"  # PTB-XL 1.0.3 ecg_id


def _ecg_fields(observation: FhirResource, report: FhirResource | None) -> dict:
    report = report or {}
    notes = [n.get("text") for n in observation.get("note") or [] if n.get("text")]
    source = next(
        (
            i.get("value")
            for i in observation.get("identifier") or []
            if i.get("system") == ECG_SOURCE_SYSTEM
        ),
        None,
    )
    findings = []
    for concept in report.get("conclusionCode") or []:
        coding = first_coding(concept)
        if coding.code:
            findings.append(EcgFinding(code=coding.code, display=coding.display or coding.code))
    return {
        "id": observation["id"],
        "recorded": parse_datetime(observation.get("effectiveDateTime")),
        "report_id": report.get("id"),
        "conclusion": report.get("conclusion"),
        "performer": (report.get("performer") or [{}])[0].get("display"),
        "findings": findings,
        "note": notes[0] if notes else None,
        "source_id": source,
    }


def to_ecg(observation: FhirResource, report: FhirResource | None) -> Ecg:
    return Ecg(**_ecg_fields(observation, report))


def to_ecg_detail(observation: FhirResource, report: FhirResource | None) -> EcgDetail:
    """The recording with its samples. All leads must share period, origin and
    factor (one recording, one device); otherwise ValueError."""
    leads, settings = [], set()
    for component in observation.get("component") or []:
        sampled = component.get("valueSampledData")
        if not sampled:
            continue
        origin = float((sampled.get("origin") or {}).get("value") or 0)
        settings.add((float(sampled["period"]), origin, float(sampled.get("factor") or 1)))
        name = concept_text(component.get("code")) or "?"
        leads.append(EcgLead(name=name, samples=[int(v) for v in sampled["data"].split()]))
    if len(settings) != 1:
        raise ValueError("ECG leads differ in period, origin or factor")
    period, origin, factor = settings.pop()
    return EcgDetail(
        **_ecg_fields(observation, report),
        sampling_rate=1000 / period,
        origin=origin,
        factor=factor,
        leads=leads,
    )


# --- AI ECG analyses (K1, DiagnosticReport) ---------------------------------

ECG_ANALYSIS_CATEGORY = ("urn:medai:report-category", "ai-ecg-analysis")
ECG_ANALYSIS_STRUCTURE = "application/vnd.medai.k1-analysis+json"


def is_ecg_analysis(report: FhirResource) -> bool:
    return any(
        (coding.get("system"), coding.get("code")) == ECG_ANALYSIS_CATEGORY
        for category in report.get("category") or []
        for coding in category.get("coding") or []
    )


def ecg_analysis_structure(report: FhirResource) -> dict:
    """The JSON attachment the K1 module stores (empty if missing or broken)."""
    for form in report.get("presentedForm") or []:
        if (form.get("contentType") or "").startswith(ECG_ANALYSIS_STRUCTURE):
            try:
                data = json.loads(base64.b64decode(form.get("data") or ""))
            except (binascii.Error, ValueError):
                return {}
            return data if isinstance(data, dict) else {}
    return {}


def to_ecg_analysis(report: FhirResource) -> EcgAnalysis:
    data = ecg_analysis_structure(report)
    model = data.get("model") or {}
    released_at = next(
        (
            e.get("valueDateTime")
            for e in report.get("extension") or []
            if e.get("url") == RELEASED_AT
        ),
        None,
    )
    rhythm = data.get("rhythm")
    return EcgAnalysis(
        id=report["id"],
        ecg_id=(data.get("ecg") or "").removeprefix("Observation/") or None,
        status=report.get("status") or "preliminary",
        created=parse_datetime(report.get("issued")),
        conclusion=report.get("conclusion"),
        model=model.get("name"),
        model_version=model.get("version"),
        model_citation=model.get("citation"),
        model_weights=model.get("weights"),
        requested_by=(data.get("requested_by") or {}).get("display"),
        released_by=((report.get("resultsInterpreter") or [{}])[0].get("display")),
        released_at=parse_datetime(released_at),
        findings=[EcgAnalysisFinding(**f) for f in data.get("findings") or []],
        rhythm=EcgRhythm(**rhythm) if isinstance(rhythm, dict) else None,
        hints=list(data.get("hints") or []),
        evidence=[EcgEvidence(**e) for e in data.get("evidence") or []],
    )
