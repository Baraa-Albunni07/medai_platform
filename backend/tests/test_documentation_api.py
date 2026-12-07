import json

from tests.conftest import bundle, condition, patient

NEW_PATIENT = {
    "family": "Muster",
    "given": "Erika",
    "gender": "female",
    "birth_date": "1980-05-01",
}


def mock_recorder(fhir_mock):
    return fhir_mock.put("/Practitioner/medai-demo-doctor").respond(
        json={"resourceType": "Practitioner", "id": "medai-demo-doctor"}
    )


def test_create_patient_registers_recorder_and_posts_patient(client, fhir_mock):
    recorder = mock_recorder(fhir_mock)
    route = fhir_mock.post("/Patient").respond(
        201, json={**patient("new1", family="Muster", given=("Erika",)), "meta": {"versionId": "1"}}
    )

    response = client.post("/patients", json=NEW_PATIENT)

    assert response.status_code == 201
    assert response.json()["id"] == "new1"
    assert recorder.called
    sent = json.loads(route.calls.last.request.content)
    assert sent["name"][0]["family"] == "Muster"
    assert sent["identifier"][0]["value"].startswith("MEDAI-")


def test_create_patient_validation_errors_are_422(client, fhir_mock):
    response = client.post("/patients", json={**NEW_PATIENT, "birth_date": "2999-01-01"})
    assert response.status_code == 422


def test_update_patient_sends_if_match_and_maps_conflict_to_409(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json={**patient("p1"), "meta": {"versionId": "7"}})
    route = fhir_mock.put("/Patient/p1").respond(412, json={"resourceType": "OperationOutcome"})

    response = client.put("/patients/p1", json=NEW_PATIENT)

    assert response.status_code == 409
    assert route.calls.last.request.headers["If-Match"] == 'W/"7"'


def test_vitals_are_stored_in_one_transaction(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    mock_recorder(fhir_mock)
    route = fhir_mock.post("/").respond(
        json={
            "resourceType": "Bundle",
            "entry": [
                {"response": {"location": "Observation/o1/_history/1"}},
                {"response": {"location": "Observation/o2/_history/1"}},
            ],
        }
    )

    response = client.post(
        "/patients/p1/vitals", json={"systolic": 130, "diastolic": 85, "heart_rate": 70}
    )

    assert response.status_code == 201
    assert response.json()["ids"] == ["o1", "o2"]
    sent = json.loads(route.calls.last.request.content)
    assert sent["type"] == "transaction"
    assert len(sent["entry"]) == 2


def test_writing_for_unknown_patient_is_404(client, fhir_mock):
    fhir_mock.get("/Patient/nope").respond(404)
    mock_recorder(fhir_mock)
    response = client.post("/patients/nope/allergies", json={
        "substance": {"text": "Penicillin"}, "category": "medication"
    })  # fmt: skip
    assert response.status_code == 404


def test_unknown_catalog_code_is_422(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    mock_recorder(fhir_mock)
    response = client.post(
        "/patients/p1/conditions", json={"condition": {"code": "000", "text": "x"}}
    )
    assert response.status_code == 422
    assert "Katalog" in response.json()["detail"]


def test_medication_reason_must_belong_to_the_same_patient(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    mock_recorder(fhir_mock)
    other = {**condition("c9", "Asthma", "active", None), "subject": {"reference": "Patient/p2"}}
    fhir_mock.get("/Condition/c9").respond(json=other)

    response = client.post(
        "/patients/p1/medications",
        json={
            "medication": {"text": "Salbutamol"},
            "dosage": "bei Bedarf",
            "reason_condition_id": "c9",
        },
    )
    assert response.status_code == 422


def test_status_change_updates_with_version(client, fhir_mock):
    fhir_mock.get("/Condition/c1").respond(
        json={
            **condition("c1", "Asthma", "active", None),
            "subject": {"reference": "Patient/p1"},
            "meta": {"versionId": "2"},
        }
    )
    route = fhir_mock.put("/Condition/c1").respond(json={"resourceType": "Condition", "id": "c1"})

    response = client.patch("/patients/p1/conditions/c1", json={"status": "resolved"})

    assert response.status_code == 200
    sent = json.loads(route.calls.last.request.content)
    assert sent["clinicalStatus"]["coding"][0]["code"] == "resolved"
    assert route.calls.last.request.headers["If-Match"] == 'W/"2"'


def test_status_change_of_another_patients_entry_is_404(client, fhir_mock):
    fhir_mock.get("/Condition/c1").respond(
        json={**condition("c1", "Asthma", "active", None), "subject": {"reference": "Patient/p2"}}
    )
    route = fhir_mock.put("/Condition/c1")
    response = client.patch("/patients/p1/conditions/c1", json={"status": "resolved"})
    assert response.status_code == 404
    assert not route.called


def test_invalid_status_for_type_is_422(client, fhir_mock):
    fhir_mock.get("/MedicationRequest/m1").respond(
        json={
            "resourceType": "MedicationRequest",
            "id": "m1",
            "subject": {"reference": "Patient/p1"},
        }
    )
    response = client.patch("/patients/p1/medications/m1", json={"status": "resolved"})
    assert response.status_code == 422


def test_entries_in_error_are_hidden_from_reads(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    in_error = {
        **condition("c2", "Wrong (disorder)", "active", None),
        "verificationStatus": {"coding": [{"code": "entered-in-error"}]},
    }
    fhir_mock.get("/Condition").respond(
        json=bundle(condition("c1", "Asthma", "active", None), in_error)
    )

    response = client.get("/patients/p1/conditions")

    assert [c["id"] for c in response.json()] == ["c1"]


def test_catalog_search_endpoint(client):
    response = client.get("/catalog/medications", params={"q": "lisinopril", "limit": 5})
    assert response.status_code == 200
    assert response.json()
    assert all("lisinopril" in item["display"].lower() for item in response.json())
    assert client.get("/catalog/unknown").status_code == 422
