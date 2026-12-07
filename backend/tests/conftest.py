"""Shared fixtures: the app runs against a mocked FHIR server (respx),
so tests need neither Docker nor network access."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
import respx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

FHIR = "http://fhir.test/fhir"


@pytest.fixture
def fhir_mock() -> Iterator[respx.MockRouter]:
    with respx.mock(base_url=FHIR, assert_all_called=False) as mock:
        yield mock


@pytest.fixture
def client(fhir_mock: respx.MockRouter) -> Iterator[TestClient]:
    settings = Settings(fhir_base_url=FHIR, fhir_timeout_s=5, cors_origins=[])
    with TestClient(create_app(settings)) as test_client:
        yield test_client


# --- FHIR resource builders ------------------------------------------------


def bundle(*resources: dict, total: int | None = None, next_url: str | None = None) -> dict:
    links = [{"relation": "self", "url": f"{FHIR}/x"}]
    if next_url:
        links.append({"relation": "next", "url": next_url})
    result = {
        "resourceType": "Bundle",
        "type": "searchset",
        "link": links,
        "entry": [{"resource": r} for r in resources],
    }
    if total is not None:
        result["total"] = total
    return result


def patient(pid: str = "p1", family: str = "Rogahn", given: tuple = ("Abe", "Ernie")) -> dict:
    return {
        "resourceType": "Patient",
        "id": pid,
        "name": [
            {"use": "maiden", "family": "Maiden", "given": ["Old"]},
            {"use": "official", "family": family, "given": list(given), "prefix": ["Mr."]},
        ],
        "gender": "male",
        "birthDate": "1980-06-15",
        "identifier": [
            {"system": "https://github.com/synthetichealth/synthea", "value": pid},
            {"type": {"coding": [{"code": "MR"}]}, "value": "MRN-42"},
        ],
        "telecom": [{"system": "phone", "value": "555-0100"}],
        "address": [{"line": ["1 Main St"], "city": "Boston", "state": "MA", "country": "US"}],
        "maritalStatus": {"text": "Never Married"},
        "communication": [{"language": {"text": "English (United States)"}}],
    }


def lab(oid: str, code: str, display: str, value, when: str, unit: str = "mg/dL") -> dict:
    obs = {
        "resourceType": "Observation",
        "id": oid,
        "status": "final",
        "category": [{"coding": [{"code": "laboratory"}]}],
        "code": {"coding": [{"system": "http://loinc.org", "code": code, "display": display}]},
        "effectiveDateTime": when,
    }
    if isinstance(value, int | float):
        obs["valueQuantity"] = {"value": value, "unit": unit}
    else:
        obs["valueCodeableConcept"] = {"text": value}
    return obs


def condition(cid: str, display: str, status: str, onset: str | None) -> dict:
    result = {
        "resourceType": "Condition",
        "id": cid,
        "clinicalStatus": {"coding": [{"code": status}]},
        "code": {"coding": [{"system": "http://snomed.info/sct", "code": "1", "display": display}]},
    }
    if onset:
        result["onsetDateTime"] = onset
    return result
