"""Facts of a report: what the model may talk about, and nothing else.

Every fact carries the id of the FHIR resource it comes from, so each
sentence of an explanation can point back to its source. Values and units
are taken from the report as they are; the model never computes them.
(Reference ranges and high/normal/low flags follow in the next step.)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.fhir import Resource


@dataclass(frozen=True)
class Fact:
    #: "Observation/<id>": the source every sentence must cite
    source: str
    loinc: str | None
    name: str
    value: float | None
    value_text: str | None
    unit: str | None


@dataclass(frozen=True)
class ReportFacts:
    report: str  # "DiagnosticReport/<id>"
    patient: str  # "Patient/<id>"
    title: str
    effective: datetime | None
    facts: list[Fact]


def _coding(concept: Resource | None) -> Resource:
    return ((concept or {}).get("coding") or [{}])[0]


def _text(concept: Resource | None) -> str | None:
    if not concept:
        return None
    return concept.get("text") or _coding(concept).get("display")


def to_fact(obs: Resource) -> Fact:
    quantity = obs.get("valueQuantity") or {}
    value = quantity.get("value")
    numeric = isinstance(value, int | float)
    return Fact(
        source=f"Observation/{obs['id']}",
        loinc=_coding(obs.get("code")).get("code"),
        name=_text(obs.get("code")) or "?",
        value=float(value) if numeric else None,
        value_text=None
        if numeric
        else (_text(obs.get("valueCodeableConcept")) or obs.get("valueString")),
        unit=quantity.get("unit") if numeric else None,
    )


def report_facts(report: Resource, results: list[Resource]) -> ReportFacts:
    effective = report.get("effectiveDateTime")
    return ReportFacts(
        report=f"DiagnosticReport/{report['id']}",
        patient=(report.get("subject") or {}).get("reference", ""),
        title=_text(report.get("code")) or "Laborbefund",
        effective=datetime.fromisoformat(effective) if effective else None,
        facts=[to_fact(obs) for obs in results],
    )
