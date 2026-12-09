"""Patient explanations (P1): created via the module, released or discarded by doctors."""

import base64
import json

import respx

from tests.conftest import bearer, bundle, patient

P1 = "http://127.0.0.1:8010"  # default P1_URL outside Docker
STRUCTURE = {
    "version": 1,
    "language": "de",
    "report": "DiagnosticReport/r1",
    "model": {"name": "medgemma:4b", "version": "9fe4e9a6c9bd"},
    "reference_source": "https://en.wikipedia.org/w/index.php?oldid=1",
    "requested_by": {"reference": "Practitioner/medai-user-dr.test", "display": "Dr. Test"},
    "facts": [
        {"id": "F1", "source": "Observation/o1", "loinc": "6298-4", "name": "Kalium",
         "value": "5,6 mmol/L", "reference_range": "3,5–5,1 mmol/L", "flag": "high",
         "flag_text": "oberhalb des Referenzbereichs"}
    ],
    "sentences": [
        {"text": "Hier ist eine Erklärung.", "facts": [], "sources": [], "origin": "system"},
        {"text": "Ihr Kalium liegt oberhalb des Referenzbereichs.", "facts": ["F1"],
         "sources": ["Observation/o1"], "origin": "model"},
    ],
    "removed": [{"text": "x", "problems": ["y"]}],
}  # fmt: skip


def document(did="d1", pid="p1", doc_status="preliminary", status="current", version="1"):
    data = base64.b64encode(json.dumps(STRUCTURE).encode()).decode()
    return {
        "resourceType": "DocumentReference",
        "id": did,
        "meta": {"versionId": version},
        "status": status,
        "docStatus": doc_status,
        "category": [
            {"coding": [{"system": "urn:medai:document-category", "code": "patient-explanation"}]}
        ],
        "subject": {"reference": f"Patient/{pid}"},
        "date": "2026-12-08T20:00:00+00:00",
        "description": "Erklärung für Patienten: Elektrolyte, Niere, Blutzucker",
        "context": {"related": [{"reference": "DiagnosticReport/r1"}]},
        "content": [
            {"attachment": {"contentType": "text/plain; charset=utf-8", "data": ""}},
            {
                "attachment": {
                    "contentType": "application/vnd.medai.p1-explanation+json; version=1",
                    "data": data,
                }
            },
        ],
    }


def nurse(make_token):
    return bearer(make_token(roles=("pflege",), username="pflege.test", name="Jonas Test"))


def mock_recorder(fhir_mock):
    fhir_mock.put("/Practitioner/medai-user-dr.test").respond(
        json={"resourceType": "Practitioner", "id": "medai-user-dr.test"}
    )


def test_doctor_creates_an_explanation_via_the_module(client, fhir_mock):
    mock_recorder(fhir_mock)
    fhir_mock.get("/DocumentReference/d1").respond(json=document())
    with respx.mock(base_url=P1) as p1:
        call = p1.post("/v1/explanations").respond(json={"document": "DocumentReference/d1"})
        response = client.post("/patients/p1/reports/r1/explanations")

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == "d1"
    assert body["status"] == "preliminary"
    assert body["title"] == "Elektrolyte, Niere, Blutzucker"
    assert body["report_id"] == "r1"
    assert (body["model"], body["model_version"]) == ("medgemma:4b", "9fe4e9a6c9bd")
    assert body["requested_by"] == "Dr. Test"
    assert body["sentences"][1]["facts"] == ["F1"]
    assert body["facts"][0]["flag"] == "high"
    assert body["removed_sentences"] == 1
    sent = json.loads(call.calls.last.request.content)
    assert sent == {
        "patient_id": "p1",
        "report_id": "r1",
        "language": "de",
        "requested_by": {"reference": "Practitioner/medai-user-dr.test", "display": "Dr. Test"},
    }


def test_language_is_passed_to_the_module_and_unknown_ones_refused(client, fhir_mock):
    mock_recorder(fhir_mock)
    fhir_mock.get("/DocumentReference/d1").respond(json=document())
    with respx.mock(base_url=P1) as p1:
        call = p1.post("/v1/explanations").respond(json={"document": "DocumentReference/d1"})
        assert (
            client.post("/patients/p1/reports/r1/explanations", json={"language": "tr"}).status_code
            == 201
        )
        assert json.loads(call.calls.last.request.content)["language"] == "tr"
        assert (
            client.post("/patients/p1/reports/r1/explanations", json={"language": "xx"}).status_code
            == 422
        )


def test_translated_sentences_keep_the_german_original(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    structure = {**STRUCTURE, "language": "en", "title": "Blood fats", "title_de": "Blutfette",
                 "sentences": [{"text": "Your potassium is above the range.", "text_de": "Ihr Kalium liegt oberhalb.",
                                "facts": ["F1"], "origin": "model"}]}  # fmt: skip
    doc = document()
    doc["content"][1]["attachment"]["data"] = base64.b64encode(
        json.dumps(structure).encode()
    ).decode()
    fhir_mock.get("/DocumentReference").respond(json=bundle(doc))
    [explanation] = client.get("/patients/p1/explanations").json()
    assert (explanation["language"], explanation["title"], explanation["title_de"]) == (
        "en",
        "Blood fats",
        "Blutfette",
    )
    assert explanation["sentences"][0]["text_de"] == "Ihr Kalium liegt oberhalb."


def test_nurse_may_not_create_or_release(anonymous_client, fhir_mock, make_token):
    for path in ("/patients/p1/reports/r1/explanations", "/patients/p1/explanations/d1/release"):
        response = anonymous_client.post(path, headers=nurse(make_token))
        assert response.status_code == 403
        assert "Patientenerklärungen" in response.json()["detail"]
    assert not fhir_mock.calls


def test_rejected_explanation_passes_the_problems_on(client, fhir_mock):
    mock_recorder(fhir_mock)
    with respx.mock(base_url=P1) as p1:
        p1.post("/v1/explanations").respond(
            422,
            json={
                "detail": "Die Erklärung hat die Prüfung nicht bestanden.",
                "problems": ["F1 fehlt"],
            },
        )
        response = client.post("/patients/p1/reports/r1/explanations")
    assert response.status_code == 422
    assert response.json()["detail"]["problems"] == ["F1 fehlt"]


def test_unreachable_module_is_503(client, fhir_mock):
    mock_recorder(fhir_mock)
    with respx.mock(base_url=P1) as p1:
        p1.post("/v1/explanations").mock(side_effect=__import__("httpx").ConnectError("refused"))
        response = client.post("/patients/p1/reports/r1/explanations")
    assert response.status_code == 503


def test_list_hides_discarded_explanations(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    route = fhir_mock.get("/DocumentReference").respond(
        json=bundle(document("d1"), document("d2", status="entered-in-error"))
    )
    response = client.get("/patients/p1/explanations")
    assert [e["id"] for e in response.json()] == ["d1"]
    assert (
        route.calls.last.request.url.params["category"]
        == "urn:medai:document-category|patient-explanation"
    )


def test_release_makes_it_final_with_provenance(client, fhir_mock):
    mock_recorder(fhir_mock)
    released = {**document(doc_status="final", version="2"),
                "authenticator": {"reference": "Practitioner/medai-user-dr.test", "display": "Dr. Test"},
                "extension": [{"url": "urn:medai:fhir:extension:released-at", "valueDateTime": "2026-12-08T21:00:00+00:00"}]}  # fmt: skip
    fhir_mock.get("/DocumentReference/d1").mock(
        side_effect=[
            __import__("httpx").Response(200, json=document()),
            __import__("httpx").Response(200, json=released),
        ]
    )
    transaction = fhir_mock.post("/").respond(
        json={"resourceType": "Bundle", "entry": [
            {"response": {"location": "DocumentReference/d1/_history/2"}},
            {"response": {"location": "Provenance/pv2/_history/1"}},
        ]}
    )  # fmt: skip

    response = client.post("/patients/p1/explanations/d1/release")

    assert response.status_code == 200
    assert response.json()["status"] == "final"
    assert response.json()["released_by"] == "Dr. Test"
    put, provenance = json.loads(transaction.calls.last.request.content)["entry"]
    assert put["request"] == {"method": "PUT", "url": "DocumentReference/d1", "ifMatch": 'W/"1"'}
    assert put["resource"]["docStatus"] == "final"
    assert put["resource"]["authenticator"]["reference"] == "Practitioner/medai-user-dr.test"
    assert provenance["resource"]["agent"][0]["type"]["coding"][0]["code"] == "verifier"
    assert provenance["resource"]["target"] == [{"reference": "DocumentReference/d1"}]


def test_release_twice_is_409(client, fhir_mock):
    fhir_mock.get("/DocumentReference/d1").respond(json=document(doc_status="final"))
    assert client.post("/patients/p1/explanations/d1/release").status_code == 409


def test_another_patients_explanation_is_404(client, fhir_mock):
    fhir_mock.get("/DocumentReference/d1").respond(json=document(pid="p2"))
    assert client.post("/patients/p1/explanations/d1/release").status_code == 404
    assert client.post("/patients/p1/explanations/d1/discard").status_code == 404


def test_discard_marks_entered_in_error(client, fhir_mock):
    mock_recorder(fhir_mock)
    fhir_mock.get("/DocumentReference/d1").respond(json=document())
    transaction = fhir_mock.post("/").respond(json={"resourceType": "Bundle", "entry": []})
    response = client.post("/patients/p1/explanations/d1/discard")
    assert response.status_code == 204
    put = json.loads(transaction.calls.last.request.content)["entry"][0]
    assert put["resource"]["status"] == "entered-in-error"


def test_notes_do_not_list_explanations(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    note = {"resourceType": "DocumentReference", "id": "n1", "status": "current",
            "subject": {"reference": "Patient/p1"}, "description": "Visite", "content": []}  # fmt: skip
    fhir_mock.get("/DocumentReference").respond(json=bundle(note, document("d1")))
    assert [n["id"] for n in client.get("/patients/p1/notes").json()] == ["n1"]


def test_overview_lists_recent_explanations_with_their_patient(client, fhir_mock):
    route = fhir_mock.get("/DocumentReference").respond(
        json=bundle(document("d1"), document("d2", status="entered-in-error"), patient("p1"))
    )
    response = client.get("/explainer/explanations")
    assert response.status_code == 200
    [item] = response.json()
    assert item["id"] == "d1"
    assert item["patient"]["id"] == "p1"
    assert route.calls.last.request.url.params["_include"] == "DocumentReference:subject"


def test_status_reports_model_readiness(client):
    with respx.mock(base_url=P1) as p1:
        p1.get("/health").respond(
            json={
                "fhir": "up",
                "model": {"status": "ready", "name": "medgemma:4b", "version": "abc"},
            }
        )
        assert client.get("/explainer/status").json()["status"] == "ready"
        p1.get("/health").respond(
            json={"fhir": "up", "model": {"status": "unavailable", "detail": "not installed"}}
        )
        assert client.get("/explainer/status").json() == {
            "status": "model-unavailable", "model": None, "model_version": None, "detail": "not installed",
        }  # fmt: skip
        p1.get("/health").mock(side_effect=__import__("httpx").ConnectError("refused"))
        assert client.get("/explainer/status").json()["status"] == "unreachable"


def test_overview_needs_a_login(anonymous_client):
    assert anonymous_client.get("/explainer/explanations").status_code == 401
