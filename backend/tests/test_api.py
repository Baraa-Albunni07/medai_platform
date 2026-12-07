import httpx

from tests.conftest import FHIR, bundle, condition, lab, patient


def test_search_patients_translates_paging_to_fhir(client, fhir_mock):
    route = fhir_mock.get("/Patient").respond(json=bundle(patient("p3"), total=45))

    response = client.get("/patients", params={"name": "abe", "page": 3, "page_size": 10})

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 45
    assert body["page"] == 3
    assert body["items"][0]["name"] == "Abe Ernie Rogahn"
    sent = route.calls.last.request.url.params
    assert sent["name"] == "abe"
    assert sent["_count"] == "10"
    assert sent["_offset"] == "20"


def test_search_rejects_oversized_page(client):
    assert client.get("/patients", params={"page_size": 500}).status_code == 422


def test_get_patient_returns_detail(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))

    response = client.get("/patients/p1")

    assert response.status_code == 200
    assert response.json()["address"]["city"] == "Boston"


def test_unknown_patient_is_404(client, fhir_mock):
    fhir_mock.get("/Patient/nope").respond(404)
    assert client.get("/patients/nope").status_code == 404


def test_unknown_patient_subresource_is_404_not_empty_list(client, fhir_mock):
    fhir_mock.get("/Patient/nope").respond(404)
    fhir_mock.get("/Condition").respond(json=bundle())
    assert client.get("/patients/nope/conditions").status_code == 404


def test_invalid_patient_id_is_rejected_before_calling_fhir(client, fhir_mock):
    route = fhir_mock.get(url__regex=r".*")
    assert client.get("/patients/bad id!").status_code == 422
    assert not route.called


def test_fhir_unreachable_is_502(client, fhir_mock):
    fhir_mock.get("/Patient/p1").mock(side_effect=httpx.ConnectError("refused"))
    response = client.get("/patients/p1")
    assert response.status_code == 502
    assert response.json() == {"detail": "FHIR server unreachable"}


def test_labs_follow_next_links_across_pages(client, fhir_mock):
    page2_url = f"{FHIR}?_getpages=abc&_getpagesoffset=1"
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    fhir_mock.get("/Observation").respond(
        json=bundle(lab("o1", "4548-4", "HbA1c", 5.9, "2020-01-01T00:00:00Z"), next_url=page2_url)
    )
    fhir_mock.get(page2_url).respond(
        json=bundle(lab("o2", "4548-4", "HbA1c", 6.4, "2023-01-01T00:00:00Z"))
    )

    response = client.get("/patients/p1/labs")

    assert response.status_code == 200
    [series] = response.json()
    assert [v["value"] for v in series["values"]] == [5.9, 6.4]
    assert series["latest"]["observation_id"] == "o2"


def test_conditions_filter_is_passed_to_fhir(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    route = fhir_mock.get("/Condition").respond(
        json=bundle(condition("c1", "Hypertension (disorder)", "active", "2015-01-01T00:00:00Z"))
    )

    response = client.get("/patients/p1/conditions", params={"clinical_status": "active"})

    assert response.status_code == 200
    assert response.json()[0]["kind"] == "disorder"
    params = route.calls.last.request.url.params
    assert params["clinical-status"] == "active"
    assert params["patient"] == "p1"


def test_health_reports_fhir_down(client, fhir_mock):
    fhir_mock.get("/metadata").mock(side_effect=httpx.ConnectError("refused"))
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["fhir"] == "down"


def test_vitals_endpoint_queries_vital_signs_category(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    route = fhir_mock.get("/Observation").respond(
        json=bundle(lab("v1", "8867-4", "Heart rate", 72, "2024-01-01T00:00:00Z", unit="/min"))
    )

    response = client.get("/patients/p1/vitals")

    assert response.status_code == 200
    assert response.json()[0]["latest"]["value"] == 72
    assert route.calls.last.request.url.params["category"] == "vital-signs"


def test_allergies_are_sorted_high_criticality_first(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    fhir_mock.get("/AllergyIntolerance").respond(
        json=bundle(
            {
                "resourceType": "AllergyIntolerance",
                "id": "a1",
                "criticality": "low",
                "code": {"text": "Dust mite"},
            },
            {
                "resourceType": "AllergyIntolerance",
                "id": "a2",
                "criticality": "high",
                "code": {"text": "Peanut"},
            },
        )
    )

    response = client.get("/patients/p1/allergies")

    assert [a["display"] for a in response.json()] == ["Peanut", "Dust mite"]


def test_encounters_are_newest_first(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    fhir_mock.get("/Encounter").respond(
        json=bundle(
            {"resourceType": "Encounter", "id": "old", "period": {"start": "2020-01-01T00:00:00Z"}},
            {"resourceType": "Encounter", "id": "new", "period": {"start": "2025-01-01T00:00:00Z"}},
        )
    )

    response = client.get("/patients/p1/encounters")

    assert [e["id"] for e in response.json()] == ["new", "old"]


def test_fhir_searches_bypass_the_server_search_cache(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    route = fhir_mock.get("/Condition").respond(json=bundle())

    client.get("/patients/p1/conditions")

    # Without it HAPI may return a cached result that misses a just-saved entry.
    assert route.calls.last.request.headers["Cache-Control"] == "no-cache"


def test_archive_lists_studies_with_their_patient(client, fhir_mock):
    route = fhir_mock.get("/ImagingStudy").respond(
        json=bundle(
            {
                "resourceType": "ImagingStudy",
                "id": "i1",
                "identifier": [{"value": "urn:oid:1.2.3"}],
                "started": "2013-06-28",
                "subject": {"reference": "Patient/p1"},
                "endpoint": [{"reference": "Endpoint/medai-orthanc-dicomweb"}],
            },
            patient("p1"),
        )
    )

    response = client.get("/imaging/studies")

    assert response.status_code == 200
    [study] = response.json()
    assert study["viewable"] is True
    assert study["patient"]["name"] == "Abe Ernie Rogahn"
    params = route.calls.last.request.url.params
    assert params["endpoint"] == "Endpoint/medai-orthanc-dicomweb"
    assert params["_include"] == "ImagingStudy:subject"


def test_search_by_birthdate_and_identifier(client, fhir_mock):
    route = fhir_mock.get("/Patient").respond(json=bundle(patient("p1"), total=1))

    response = client.get(
        "/patients", params={"birthdate": "1980-06-15", "identifier": "MEDAI-1A2B3C4D"}
    )

    assert response.status_code == 200
    sent = route.calls.last.request.url.params
    assert sent["birthdate"] == "1980-06-15"
    assert sent["identifier"] == "MEDAI-1A2B3C4D"


def test_search_rejects_malformed_identifier(client):
    assert client.get("/patients", params={"identifier": "x|y"}).status_code == 422
    assert client.get("/patients", params={"birthdate": "15.06.1980"}).status_code == 422


def test_worklist_counts_and_open_encounters_with_patient(client, fhir_mock):
    def by_params(request):
        params = request.url.params
        if request.url.path.endswith("/Patient"):
            total = 3 if "identifier" in params else 500
            return httpx.Response(200, json={"resourceType": "Bundle", "total": total})
        return httpx.Response(200, json={"resourceType": "Bundle", "total": 40})

    fhir_mock.get("/Patient").mock(side_effect=by_params)
    fhir_mock.get("/ImagingStudy").mock(side_effect=by_params)
    fhir_mock.get("/Encounter").respond(
        json=bundle(
            {
                "resourceType": "Encounter",
                "id": "e1",
                "status": "in-progress",
                "class": {"code": "EMER"},
                "period": {"start": "2026-12-07T08:00:00Z"},
                "subject": {"reference": "Patient/p1"},
            },
            patient("p1"),
        )
    )

    body = client.get("/worklist").json()

    assert (body["patients_total"], body["patients_registered"], body["archived_studies"]) == (
        500,
        3,
        40,
    )
    assert body["open_encounters_total"] == 1
    assert body["open_encounters"][0]["patient"]["name"] == "Abe Ernie Rogahn"
    assert body["open_encounters"][0]["class_code"] == "EMER"
