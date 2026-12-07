"""Build code catalogs for data entry from the codes Synthea actually uses.

Scans the FHIR server once and writes app/catalogs/*.json: every distinct
code with its display text, how often it occurs, and (for lab tests) its unit.
The forms then suggest codes from these lists, ranked by frequency.

Usage (FHIR server with Synthea data running):
    python scripts/build_catalogs.py [FHIR_BASE_URL]

The codes come from Synthea (Apache 2.0). SNOMED CT, LOINC and RxNorm content
stays subject to the respective terminology licenses (see README).
Standard library only.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from collections import Counter
from pathlib import Path

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080/fhir").rstrip("/")
OUT = Path(__file__).resolve().parent.parent / "app" / "catalogs"
SNOMED = "http://snomed.info/sct"
LOINC = "http://loinc.org"
RXNORM = "http://www.nlm.nih.gov/research/umls/rxnorm"


def pages(query: str):
    """Yield all resources of a search, following the Bundle's next links."""
    url = f"{BASE}/{query}"
    while url:
        with urllib.request.urlopen(url, timeout=300) as response:
            bundle = json.load(response)
        for entry in bundle.get("entry", []):
            yield entry["resource"]
        url = next(
            (link["url"] for link in bundle.get("link", []) if link["relation"] == "next"), None
        )


def first(concept: dict | None, system: str) -> dict | None:
    for coding in (concept or {}).get("coding", []):
        if coding.get("system") == system and coding.get("code"):
            return coding
    return None


def collect(query: str, extract, system: str, with_unit: bool = False) -> list[dict]:
    counts: Counter[str] = Counter()
    displays: dict[str, str] = {}
    units: dict[str, Counter[str]] = {}
    for resource in pages(query):
        for concept, unit in extract(resource):
            coding = first(concept, system)
            if not coding:
                continue
            code = coding["code"]
            counts[code] += 1
            displays.setdefault(code, coding.get("display") or concept.get("text") or code)
            if with_unit and unit:
                units.setdefault(code, Counter())[unit] += 1
    items = []
    for code, count in counts.most_common():
        item = {"system": system, "code": code, "display": displays[code], "count": count}
        if with_unit:
            item["unit"] = units[code].most_common(1)[0][0] if code in units else None
        items.append(item)
    return items


def write(name: str, items: list[dict]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.json"
    path.write_text(json.dumps(items, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{name}: {len(items)} codes -> {path.name}")


def main() -> None:
    write(
        "conditions",
        collect("Condition?_count=1000&_elements=code", lambda r: [(r.get("code"), None)], SNOMED),
    )
    write(
        "medications",
        collect(
            "MedicationRequest?_count=1000&_elements=medicationCodeableConcept",
            lambda r: [(r.get("medicationCodeableConcept"), None)],
            RXNORM,
        ),
    )
    write(
        "allergies",
        collect(
            "AllergyIntolerance?_count=1000&_elements=code",
            lambda r: [(r.get("code"), None)],
            SNOMED,
        ),
    )
    write(
        "labs",
        collect(
            "Observation?category=laboratory&_count=1000&_elements=code,valueQuantity",
            lambda r: (
                [(r.get("code"), (r.get("valueQuantity") or {}).get("unit"))]
                if "valueQuantity" in r
                else []
            ),
            LOINC,
            with_unit=True,
        ),
    )
    write(
        "encounter_types",
        collect(
            "Encounter?_count=1000&_elements=type",
            lambda r: [(t, None) for t in r.get("type", [])],
            SNOMED,
        ),
    )
    write(
        "careplan_activities",
        collect(
            "CarePlan?_count=1000&_elements=activity",
            lambda r: [((a.get("detail") or {}).get("code"), None) for a in r.get("activity", [])],
            SNOMED,
        ),
    )


if __name__ == "__main__":
    main()
