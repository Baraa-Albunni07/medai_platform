"""Shared fixtures: the app runs against a mocked FHIR server (respx) and
accepts tokens signed with a key generated for the test session, so tests
need neither Docker, Keycloak nor network access."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator

import httpx
import jwt
import pytest
import respx
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.auth import TokenVerifier
from app.config import Settings
from app.main import create_app

FHIR = "http://fhir.test/fhir"
ISSUER = "http://keycloak.test/realms/medai"
AUDIENCE = "medai-api"
KID = "test-key"

TokenFactory = Callable[..., str]


@pytest.fixture(scope="session")
def signing_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def jwks_of(private_key: rsa.RSAPrivateKey, kid: str = KID) -> dict:
    """The public half as a JWKS document, as Keycloak publishes it."""
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk.update(kid=kid, use="sig", alg="RS256")
    return {"keys": [jwk]}


def jwks_http(jwks: dict) -> httpx.AsyncClient:
    """HTTP client whose every request returns the JWKS (no network, no respx)."""
    return httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=jwks))
    )


@pytest.fixture
def make_token(signing_key: rsa.RSAPrivateKey) -> TokenFactory:
    """Build a Keycloak-like access token; keyword arguments override claims
    (None removes a claim)."""

    def factory(
        roles: tuple[str, ...] = ("arzt",),
        username: str = "dr.test",
        name: str = "Dr. Test",
        key: rsa.RSAPrivateKey | None = None,
        kid: str = KID,
        **overrides,
    ) -> str:
        now = int(time.time())
        claims = {
            "iss": ISSUER,
            "aud": [AUDIENCE, "account"],
            "sub": f"uuid-{username}",
            "typ": "Bearer",
            "iat": now,
            "exp": now + 300,
            "preferred_username": username,
            "name": name,
            "given_name": name.split()[-2] if len(name.split()) > 1 else None,
            "family_name": name.split()[-1],
            "realm_access": {"roles": ["default-roles-medai", *roles]},
        }
        claims.update(overrides)
        claims = {k: v for k, v in claims.items() if v is not None}
        return jwt.encode(claims, key or signing_key, algorithm="RS256", headers={"kid": kid})

    return factory


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def fhir_mock() -> Iterator[respx.MockRouter]:
    with respx.mock(base_url=FHIR, assert_all_called=False) as mock:
        yield mock


@pytest.fixture
def anonymous_client(
    fhir_mock: respx.MockRouter, signing_key: rsa.RSAPrivateKey
) -> Iterator[TestClient]:
    """The app without a logged-in user."""
    settings = Settings(
        fhir_base_url=FHIR,
        fhir_timeout_s=5,
        cors_origins=[],
        oidc_issuer=ISSUER,
        oidc_audience=AUDIENCE,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        app.state.verifier = TokenVerifier(
            ISSUER, AUDIENCE, settings.jwks_url, jwks_http(jwks_of(signing_key))
        )
        yield test_client


@pytest.fixture
def client(anonymous_client: TestClient, make_token: TokenFactory) -> TestClient:
    """The app with a logged-in doctor (role arzt, username dr.test)."""
    anonymous_client.headers.update(bearer(make_token()))
    return anonymous_client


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
