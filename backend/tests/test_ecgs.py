"""12-lead ECGs: recording (Observation with SampledData) and written report."""

from tests.conftest import bundle, patient

PTBXL = "https://doi.org/10.13026/kfzx-aw45"
LEADS = ["I", "II", "III", "aVR", "aVL", "aVF", "V1", "V2", "V3", "V4", "V5", "V6"]


def ecg(oid: str, pid: str = "p1", when: str = "2024-05-15T16:15:31+00:00", **extra) -> dict:
    return {
        "resourceType": "Observation",
        "id": oid,
        "identifier": [{"system": PTBXL, "value": "218"}],
        "status": "final",
        "code": {"coding": [{"system": "http://loinc.org", "code": "11524-6"}]},
        "subject": {"reference": f"Patient/{pid}"},
        "effectiveDateTime": when,
        "note": [{"text": "Demo-Zuordnung: öffentliches EKG aus PTB-XL"}],
        "component": [
            {
                "code": {"coding": [{"code": "131329"}], "text": lead},
                "valueSampledData": {
                    "origin": {"value": 0, "unit": "mV"},
                    "period": 2,
                    "factor": 0.001,
                    "dimensions": 1,
                    "data": "-50 -50 120 980",
                },
            }
            for lead in LEADS
        ],
        **extra,
    }


def ecg_report(rid: str, oid: str, **extra) -> dict:
    return {
        "resourceType": "DiagnosticReport",
        "id": rid,
        "status": "final",
        "category": [{"coding": [{"code": "EC"}]}],
        "subject": {"reference": "Patient/p1"},
        "performer": [{"display": "Kardiologie (Originalbefund aus PTB-XL)"}],
        "result": [{"reference": f"Observation/{oid}"}],
        "conclusion": "sinusrhythmus lagetyp normal av-block 1.grades",
        "conclusionCode": [
            {"coding": [{"code": "1AVB", "display": "first degree AV block"}]},
            {"coding": [{"code": "SR", "display": "sinus rhythm"}]},
        ],
        **extra,
    }


def test_ecg_list_without_samples_and_with_report(client, fhir_mock):
    fhir_mock.get("/Patient/p1").respond(json=patient("p1"))
    summary = {k: v for k, v in ecg("o1").items() if k != "component"}
    older = {**summary, "id": "o0", "effectiveDateTime": "2020-01-01T08:00:00+00:00"}
    in_error = {**summary, "id": "o9", "status": "entered-in-error"}
    observations = fhir_mock.get("/Observation").respond(json=bundle(older, summary, in_error))
    fhir_mock.get("/DiagnosticReport").respond(
        json=bundle(
            ecg_report("r1", "o1"),
            ecg_report("r0", "o0", status="entered-in-error"),
        )
    )

    response = client.get("/patients/p1/ecgs")

    assert response.status_code == 200
    first, second = response.json()
    assert first["id"] == "o1"
    assert first["report_id"] == "r1"
    assert first["conclusion"].startswith("sinusrhythmus")
    assert first["findings"] == [
        {"code": "1AVB", "display": "first degree AV block"},
        {"code": "SR", "display": "sinus rhythm"},
    ]
    assert first["source_id"] == "218"
    assert first["note"].startswith("Demo-Zuordnung")
    assert "leads" not in first
    # a report marked entered-in-error is not shown
    assert second["id"] == "o0" and second["report_id"] is None
    params = observations.calls.last.request.url.params
    assert params["code"] == "http://loinc.org|11524-6"
    assert "component" not in params["_elements"]


def test_one_ecg_with_samples(client, fhir_mock):
    fhir_mock.get("/Observation").respond(json=bundle(ecg("o1")))
    reports = fhir_mock.get("/DiagnosticReport").respond(json=bundle(ecg_report("r1", "o1")))

    response = client.get("/patients/p1/ecgs/o1")

    assert response.status_code == 200
    body = response.json()
    assert body["sampling_rate"] == 500
    assert body["factor"] == 0.001
    assert [lead["name"] for lead in body["leads"]] == LEADS
    assert body["leads"][0]["samples"] == [-50, -50, 120, 980]
    assert body["findings"][0]["code"] == "1AVB"
    assert reports.calls.last.request.url.params["result"] == "Observation/o1"


def test_ecg_of_another_patient_is_not_found(client, fhir_mock):
    fhir_mock.get("/Observation").respond(json=bundle(ecg("o1", pid="other")))
    fhir_mock.get("/DiagnosticReport").respond(json=bundle())

    assert client.get("/patients/p1/ecgs/o1").status_code == 404


def test_ecg_with_mixed_lead_settings_is_rejected(client, fhir_mock):
    broken = ecg("o1")
    broken["component"][3]["valueSampledData"]["period"] = 4
    fhir_mock.get("/Observation").respond(json=bundle(broken))
    fhir_mock.get("/DiagnosticReport").respond(json=bundle())

    assert client.get("/patients/p1/ecgs/o1").status_code == 422


def test_ecgs_need_a_login(anonymous_client):
    assert anonymous_client.get("/patients/p1/ecgs").status_code == 401
