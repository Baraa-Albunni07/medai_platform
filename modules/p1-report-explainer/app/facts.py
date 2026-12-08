"""Facts of a report: what the model may talk about, and nothing else.

Every fact has a short id (F1, F2, ...) that sentences cite, and the id of
the FHIR resource it comes from. Values, units, reference ranges and the
flag (low / normal / high) are computed here from the report and a reference
table with its source (data/reference_ranges.json): the model never computes
or judges a value, it only phrases what this module hands it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Literal

from app.fhir import Resource

Flag = Literal["low", "normal", "high", "none"]
Sex = Literal["male", "female"] | None

FLAG_TEXT: dict[Flag, str] = {
    "low": "unterhalb des Referenzbereichs",
    "normal": "im Referenzbereich",
    "high": "oberhalb des Referenzbereichs",
    "none": "keine Bewertung möglich (kein Referenzbereich)",
}

UNIT_LABELS = {"10*3/uL": "Tsd./µl", "10*6/uL": "Mio./µl", "mL/min": "ml/min"}

REFERENCE_FILE = Path(__file__).parent / "data" / "reference_ranges.json"


@cache
def reference_table() -> dict:
    return json.loads(REFERENCE_FILE.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Fact:
    id: str  # "F1": what sentences cite
    source: str  # "Observation/<id>": the FHIR resource behind it
    loinc: str | None
    name: str  # German name if known, else the LOINC display
    value: float | None
    value_text: str | None
    unit: str | None
    low: float | None = None
    high: float | None = None
    flag: Flag = "none"
    note: str | None = None

    @property
    def shown_value(self) -> str:
        if self.value is None:
            return self.value_text or "kein Wert"
        return f"{german_number(self.value)} {unit_label(self.unit)}".strip()

    @property
    def range_text(self) -> str | None:
        unit = unit_label(self.unit)
        if self.low is not None and self.high is not None:
            return f"{german_number(self.low)}–{german_number(self.high)} {unit}".strip()
        if self.high is not None:
            return f"unter {german_number(self.high)} {unit}".strip()
        if self.low is not None:
            return f"über {german_number(self.low)} {unit}".strip()
        return None


@dataclass(frozen=True)
class ReportFacts:
    report: str  # "DiagnosticReport/<id>"
    patient: str  # "Patient/<id>"
    title: str
    effective: datetime | None
    facts: list[Fact] = field(default_factory=list)

    def by_id(self) -> dict[str, Fact]:
        return {fact.id: fact for fact in self.facts}


def german_number(value: float) -> str:
    """73.14 -> "73,14", 5.0 -> "5": at most two decimals, German comma."""
    return f"{round(value, 2):g}".replace(".", ",")


def unit_label(unit: str | None) -> str:
    return UNIT_LABELS.get(unit or "", unit or "")


def _coding(concept: Resource | None) -> Resource:
    return ((concept or {}).get("coding") or [{}])[0]


def _text(concept: Resource | None) -> str | None:
    if not concept:
        return None
    return concept.get("text") or _coding(concept).get("display")


def reference_range(
    loinc: str | None, unit: str | None, sex: Sex
) -> tuple[dict | None, float | None, float | None]:
    """(table entry, low, high) for a test; no range if the unit differs from
    the table's (a range in another unit would give a wrong flag)."""
    entry = reference_table()["tests"].get(loinc or "")
    if entry is None:
        return None, None, None
    if unit != entry["unit"]:
        return entry, None, None
    if "low" in entry or "high" in entry:
        return entry, entry.get("low"), entry.get("high")
    if sex in ("male", "female") and sex in entry:
        low, high = entry[sex]
        return entry, low, high
    return entry, None, None


def flag_for(value: float | None, low: float | None, high: float | None) -> Flag:
    if value is None or (low is None and high is None):
        return "none"
    if low is not None and value < low:
        return "low"
    if high is not None and value > high:
        return "high"
    return "normal"


def to_fact(index: int, obs: Resource, sex: Sex) -> Fact:
    quantity = obs.get("valueQuantity") or {}
    raw = quantity.get("value")
    numeric = isinstance(raw, int | float)
    value = float(raw) if numeric else None
    unit = quantity.get("unit") if numeric else None
    loinc = _coding(obs.get("code")).get("code")
    entry, low, high = reference_range(loinc, unit, sex)
    return Fact(
        id=f"F{index}",
        source=f"Observation/{obs['id']}",
        loinc=loinc,
        name=(entry or {}).get("name") or _text(obs.get("code")) or "?",
        value=value,
        value_text=None
        if numeric
        else (_text(obs.get("valueCodeableConcept")) or obs.get("valueString")),
        unit=unit,
        low=low,
        high=high,
        flag=flag_for(value, low, high),
        note=(entry or {}).get("note") if (low is not None or high is not None) else None,
    )


def report_facts(report: Resource, results: list[Resource], sex: Sex) -> ReportFacts:
    effective = report.get("effectiveDateTime")
    return ReportFacts(
        report=f"DiagnosticReport/{report['id']}",
        patient=(report.get("subject") or {}).get("reference", ""),
        title=_text(report.get("code")) or "Laborbefund",
        effective=datetime.fromisoformat(effective) if effective else None,
        facts=[to_fact(i, obs, sex) for i, obs in enumerate(results, start=1)],
    )
