"""Login and role checks: tokens are verified (signature, issuer, audience,
expiry, type), and each role may document only its areas."""

import asyncio
import json

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.auth import TokenVerifier
from tests.conftest import AUDIENCE, ISSUER, bearer, jwks_of, patient


def nurse(make_token):
    return bearer(make_token(roles=("pflege",), username="pflege.test", name="Jonas Test"))


# --- Authentication ----------------------------------------------------------


@pytest.mark.parametrize("path", ["/patients", "/worklist", "/me", "/catalog/conditions?q=as"])
def test_every_route_needs_a_token(anonymous_client, path):
    response = anonymous_client.get(path)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_writes_without_token_are_401_and_never_reach_fhir(anonymous_client, fhir_mock):
    route = fhir_mock.post("/Patient")
    response = anonymous_client.post("/patients", json={"family": "X"})
    assert response.status_code == 401
    assert not route.called


def test_health_stays_open(anonymous_client, fhir_mock):
    fhir_mock.get("/metadata").respond(json={"resourceType": "CapabilityStatement"})
    assert anonymous_client.get("/health").status_code == 200


@pytest.mark.parametrize(
    ("overrides", "detail"),
    [
        ({"exp": 1_000_000}, "Token abgelaufen"),
        ({"iss": "http://evil.test/realms/medai"}, "Ungültiges Token"),
        ({"aud": "account"}, "Ungültiges Token"),  # token for another client
        ({"aud": None}, "Ungültiges Token"),
        ({"typ": "Refresh"}, "Kein Zugriffstoken"),
    ],
)
def test_invalid_tokens_are_rejected(anonymous_client, make_token, overrides, detail):
    response = anonymous_client.get("/me", headers=bearer(make_token(**overrides)))
    assert response.status_code == 401
    assert response.json()["detail"] == detail


def test_token_signed_by_another_key_is_rejected(anonymous_client, make_token):
    forged = make_token(key=rsa.generate_private_key(public_exponent=65537, key_size=2048))
    assert anonymous_client.get("/me", headers=bearer(forged)).status_code == 401


def test_unsigned_and_garbage_tokens_are_rejected(anonymous_client):
    # "alg: none" header with arbitrary claims, and something that is not a JWT
    unsigned = "eyJhbGciOiJub25lIiwia2lkIjoidGVzdC1rZXkifQ.eyJzdWIiOiJ4In0."
    for token in (unsigned, "not-a-token"):
        assert anonymous_client.get("/me", headers=bearer(token)).status_code == 401


def test_user_without_clinical_role_is_403(anonymous_client, make_token):
    response = anonymous_client.get("/patients", headers=bearer(make_token(roles=())))
    assert response.status_code == 403
    assert response.json()["detail"] == "Keine klinische Rolle zugewiesen"


def test_unreachable_key_endpoint_is_503(anonymous_client, make_token):
    def down(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    anonymous_client.app.state.verifier = TokenVerifier(
        ISSUER,
        AUDIENCE,
        "http://keycloak.test/certs",
        httpx.AsyncClient(transport=httpx.MockTransport(down)),
    )
    response = anonymous_client.get("/me", headers=bearer(make_token()))
    assert response.status_code == 503


def test_verifier_fetches_rotated_keys(make_token):
    """A token signed with a new key id triggers one refresh of the key set."""
    old_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    new_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    published = {"jwks": jwks_of(old_key, kid="old")}
    calls = []

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, json=published["jwks"])

    verifier = TokenVerifier(ISSUER, AUDIENCE, "http://keycloak.test/certs",
                             httpx.AsyncClient(transport=httpx.MockTransport(handler)))  # fmt: skip

    async def scenario():
        await verifier.verify(make_token(key=old_key, kid="old"))
        verifier._fetched_at -= 60  # pretend the last refresh was a minute ago
        published["jwks"] = jwks_of(new_key, kid="new")
        return await verifier.verify(make_token(key=new_key, kid="new"))

    user = asyncio.run(scenario())
    assert user.username == "dr.test"
    assert len(calls) == 2


# --- The logged-in user --------------------------------------------------------


def test_me_shows_doctor_with_all_write_permissions(client):
    me = client.get("/me").json()
    assert me["username"] == "dr.test"
    assert me["role_label"] == "Arzt"
    assert me["practitioner_id"] == "medai-user-dr.test"
    assert all(me["may_write"].values())


def test_me_shows_nurse_permissions(anonymous_client, make_token):
    me = anonymous_client.get("/me", headers=nurse(make_token)).json()
    assert me["role_label"] == "Pflege"
    allowed = {area for area, ok in me["may_write"].items() if ok}
    assert allowed == {"patients", "encounters", "vitals", "allergies", "notes"}


# --- Roles: who may document what ------------------------------------------------


@pytest.mark.parametrize(
    ("path", "body", "area"),
    [
        ("/patients/p1/conditions", {"condition": {"text": "Asthma"}}, "Diagnosen"),
        ("/patients/p1/medications", {"medication": {"text": "Ibuprofen"}, "dosage": "1-0-1"},
         "Verordnungen"),
        ("/patients/p1/labs", {"code": "4548-4", "value": 6.1}, "Laborwerte"),
        ("/patients/p1/careplans", {"title": "Plan"}, "Behandlungspläne"),
    ],
)  # fmt: skip
def test_nurse_may_not_document_doctor_areas(
    anonymous_client, fhir_mock, make_token, path, body, area
):
    response = anonymous_client.post(path, json=body, headers=nurse(make_token))
    assert response.status_code == 403
    assert response.json()["detail"] == f"Ihre Rolle (Pflege) darf keine {area} dokumentieren."
    assert not fhir_mock.calls  # rejected before anything is read or written


def test_nurse_documents_vitals_as_herself(anonymous_client, fhir_mock, make_token):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    practitioner = fhir_mock.put("/Practitioner/medai-user-pflege.test").respond(
        json={"resourceType": "Practitioner", "id": "medai-user-pflege.test"}
    )
    transaction = fhir_mock.post("/").respond(
        json={"resourceType": "Bundle", "entry": [{"response": {"location": "Observation/o1"}}]}
    )

    response = anonymous_client.post(
        "/patients/p1/vitals", json={"heart_rate": 72}, headers=nurse(make_token)
    )

    assert response.status_code == 201
    written = json.loads(practitioner.calls.last.request.content)
    assert written["name"][0]["text"] == "Jonas Test"
    assert written["qualification"][0]["code"]["text"] == "Pflege"
    assert written["identifier"] == [{"system": "urn:medai:user", "value": "pflege.test"}]
    observation = json.loads(transaction.calls.last.request.content)["entry"][0]["resource"]
    assert observation["performer"] == [
        {"reference": "Practitioner/medai-user-pflege.test", "display": "Jonas Test"}
    ]


def test_practitioner_is_written_once_per_process(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    practitioner = fhir_mock.put("/Practitioner/medai-user-dr.test").respond(
        json={"resourceType": "Practitioner", "id": "medai-user-dr.test"}
    )
    fhir_mock.post("/AllergyIntolerance").respond(
        201, json={"resourceType": "AllergyIntolerance", "id": "a1"}
    )
    body = {"substance": {"text": "Penicillin"}, "category": "medication"}
    for _ in range(2):
        assert client.post("/patients/p1/allergies", json=body).status_code == 201
    assert practitioner.call_count == 1


def observation(oid: str, category: str) -> dict:
    return {
        "resourceType": "Observation",
        "id": oid,
        "status": "final",
        "category": [{"coding": [{"code": category}]}],
        "subject": {"reference": "Patient/p1"},
        "meta": {"versionId": "1"},
    }


def test_nurse_may_mark_vitals_but_not_labs_as_entered_in_error(
    anonymous_client, fhir_mock, make_token
):
    fhir_mock.get("/Observation/v1").respond(json=observation("v1", "vital-signs"))
    fhir_mock.get("/Observation/l1").respond(json=observation("l1", "laboratory"))
    vitals_put = fhir_mock.put("/Observation/v1").respond(json={"resourceType": "Observation"})
    lab_put = fhir_mock.put("/Observation/l1")
    change = {"status": "entered-in-error"}

    ok = anonymous_client.patch(
        "/patients/p1/observations/v1", json=change, headers=nurse(make_token)
    )
    denied = anonymous_client.patch(
        "/patients/p1/observations/l1", json=change, headers=nurse(make_token)
    )

    assert ok.status_code == 200 and vitals_put.called
    assert denied.status_code == 403 and not lab_put.called
