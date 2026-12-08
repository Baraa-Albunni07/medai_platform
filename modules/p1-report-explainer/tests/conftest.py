"""Shared test data: a small basic metabolic panel of a female patient."""

from __future__ import annotations

from app.facts import Fact, ReportFacts, report_facts


def observation(oid: str, loinc: str, value: float, unit: str, text: str = "x") -> dict:
    return {
        "resourceType": "Observation",
        "id": oid,
        "status": "final",
        "code": {"coding": [{"system": "http://loinc.org", "code": loinc}], "text": text},
        "valueQuantity": {"value": value, "unit": unit},
    }


def report(pid: str = "p1", results: tuple[str, ...] = ("o1", "o2", "o3", "o4")) -> dict:
    return {
        "resourceType": "DiagnosticReport",
        "id": "r1",
        "status": "final",
        "code": {"coding": [{"system": "http://loinc.org", "code": "51990-0"}],
                 "text": "Basic metabolic panel - Blood"},
        "subject": {"reference": f"Patient/{pid}"},
        "effectiveDateTime": "2026-08-22T13:15:46+00:00",
        "result": [{"reference": f"Observation/{oid}"} for oid in results],
    }  # fmt: skip


def results() -> list[dict]:
    return [
        observation("o1", "2339-0", 73.14, "mg/dL", "Glucose [Mass/volume] in Blood"),  # normal
        observation("o2", "6298-4", 5.6, "mmol/L", "Potassium"),  # high (3.5-5.1)
        observation("o3", "38483-4", 0.87, "mg/dL", "Creatinine"),  # normal (female 0.6-1.1)
        observation("o4", "33914-3", 85.2, "mL/min", "eGFR"),  # no range
    ]


def bundle(pid: str = "p1") -> dict:
    resources = [report(pid), *results()]
    return {"resourceType": "Bundle", "entry": [{"resource": r} for r in resources]}


def sample_facts() -> ReportFacts:
    return report_facts(report(), results(), "female")


def fact(facts: ReportFacts, fid: str) -> Fact:
    return facts.by_id()[fid]
