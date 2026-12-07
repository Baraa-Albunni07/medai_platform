from datetime import date

from app import mappers
from tests.conftest import condition, lab, patient

TODAY = date(2026, 12, 7)


def test_patient_summary_uses_official_name_and_mrn():
    summary = mappers.to_patient_summary(patient(), today=TODAY)
    assert summary.name == "Abe Ernie Rogahn"
    assert summary.family == "Rogahn"
    assert summary.mrn == "MRN-42"
    assert summary.birth_date == date(1980, 6, 15)
    assert summary.age == 46
    assert summary.deceased is False


def test_patient_without_name_gets_placeholder():
    summary = mappers.to_patient_summary({"resourceType": "Patient", "id": "x"}, today=TODAY)
    assert summary.name == "(no name)"
    assert summary.mrn is None


def test_age_counts_birthday_correctly():
    born = date(1980, 6, 15)
    assert mappers.age_on(born, date(2026, 6, 14)) == 45
    assert mappers.age_on(born, date(2026, 6, 15)) == 46
    assert mappers.age_on(None, date(2026, 1, 1)) is None


def test_patient_detail_flattens_contact_data():
    detail = mappers.to_patient_detail(patient(), today=date(2026, 12, 7))
    assert detail.age == 46
    assert detail.phone == "555-0100"
    assert detail.address.city == "Boston"
    assert detail.marital_status == "Never Married"
    assert detail.language == "English (United States)"


def test_condition_kind_is_parsed_from_snomed_semantic_tag():
    disorder = mappers.to_condition(condition("c1", "Prediabetes (disorder)", "active", None))
    finding = mappers.to_condition(condition("c2", "Stress (finding)", "active", None))
    untagged = mappers.to_condition(condition("c3", "Chronic periodontitis", "resolved", None))
    assert (disorder.kind, finding.kind, untagged.kind) == ("disorder", "finding", None)
    assert untagged.clinical_status == "resolved"


def test_sort_newest_first_puts_undated_last():
    items = [
        mappers.to_condition(condition("old", "A", "active", "2010-01-01T00:00:00+00:00")),
        mappers.to_condition(condition("none", "B", "active", None)),
        mappers.to_condition(condition("new", "C", "active", "2020-01-01T00:00:00+00:00")),
    ]
    assert [c.id for c in mappers.sort_newest_first(items, "onset")] == ["new", "old", "none"]


def test_labs_are_grouped_by_code_sorted_by_date_and_skip_non_numeric():
    observations = [
        lab("o2", "4548-4", "HbA1c", 6.1, "2022-01-01T00:00:00+00:00", unit="%"),
        lab("o1", "4548-4", "HbA1c", 5.9, "2020-01-01T00:00:00+00:00", unit="%"),
        lab("o3", "2339-0", "Glucose", 99, "2021-01-01T00:00:00+00:00"),
        lab("o4", "5778-6", "Color of Urine", "Yellow", "2021-01-01T00:00:00+00:00"),
    ]
    series = mappers.to_observation_series(observations)

    assert [s.display for s in series] == ["Glucose", "HbA1c"]  # alphabetical
    hba1c = series[1]
    assert hba1c.code.code == "4548-4"
    assert hba1c.unit == "%"
    assert [v.observation_id for v in hba1c.values] == ["o1", "o2"]  # oldest first
    assert hba1c.latest.value == 6.1


def test_medication_reads_codeable_concept_and_reason():
    request = {
        "resourceType": "MedicationRequest",
        "id": "m1",
        "status": "active",
        "medicationCodeableConcept": {"coding": [{"code": "123", "display": "Metformin 500 MG"}]},
        "authoredOn": "2024-01-01T00:00:00+00:00",
        "requester": {"display": "Dr. House"},
        "reasonReference": [{"display": "Diabetes mellitus type 2 (disorder)"}],
        "dosageInstruction": [{"text": "1 tablet twice daily"}],
    }
    med = mappers.to_medication(request)
    assert med.display == "Metformin 500 MG"
    assert med.reason == "Diabetes mellitus type 2 (disorder)"
    assert med.requester == "Dr. House"
    assert med.dosage == "1 tablet twice daily"


def test_blood_pressure_panel_is_split_into_component_series():
    panel = {
        "resourceType": "Observation",
        "id": "bp1",
        "code": {"coding": [{"system": "http://loinc.org", "code": "85354-9"}]},
        "effectiveDateTime": "2024-05-01T10:00:00+00:00",
        "component": [
            {
                "code": {
                    "coding": [{"system": "http://loinc.org", "code": "8480-6"}],
                    "text": "Systolic Blood Pressure",
                },
                "valueQuantity": {"value": 128, "unit": "mm[Hg]"},
            },
            {
                "code": {
                    "coding": [{"system": "http://loinc.org", "code": "8462-4"}],
                    "text": "Diastolic Blood Pressure",
                },
                "valueQuantity": {"value": 82, "unit": "mm[Hg]"},
            },
        ],
    }
    series = mappers.to_observation_series([panel])

    assert [(s.code.code, s.latest.value) for s in series] == [("8462-4", 82), ("8480-6", 128)]
    assert all(s.values[0].observation_id == "bp1" for s in series)  # traceable to the panel
    assert series[0].unit == "mm[Hg]"


def test_allergy_collects_unique_reactions_and_worst_severity():
    allergy = mappers.to_allergy(
        {
            "resourceType": "AllergyIntolerance",
            "id": "a1",
            "type": "allergy",
            "category": ["medication"],
            "criticality": "high",
            "clinicalStatus": {"coding": [{"code": "active"}]},
            "code": {"text": "Penicillin V"},
            "recordedDate": "2010-01-01T00:00:00+00:00",
            "reaction": [
                {"manifestation": [{"text": "Hives"}], "severity": "mild"},
                {
                    "manifestation": [{"text": "Anaphylaxis"}, {"text": "Hives"}],
                    "severity": "severe",
                },
            ],
        }
    )
    assert allergy.display == "Penicillin V"
    assert allergy.categories == ["medication"]
    assert allergy.reactions == ["Hives", "Anaphylaxis"]
    assert allergy.severity == "severe"
    assert allergy.clinical_status == "active"


def test_encounter_reads_class_type_reason_and_people():
    encounter = mappers.to_encounter(
        {
            "resourceType": "Encounter",
            "id": "e1",
            "status": "finished",
            "class": {"code": "EMER"},
            "type": [{"text": "Emergency room admission (procedure)"}],
            "reasonCode": [{"coding": [{"display": "Acute bronchitis (disorder)"}]}],
            "period": {"start": "2025-02-20T08:00:00+00:00", "end": "2025-02-20T11:00:00+00:00"},
            "participant": [{"individual": {"display": "Dr. Sharyl Williamson"}}],
            "serviceProvider": {"display": "General Hospital"},
        }
    )
    assert encounter.class_code == "EMER"
    assert encounter.reason == "Acute bronchitis (disorder)"
    assert encounter.practitioner == "Dr. Sharyl Williamson"
    assert encounter.location == "General Hospital"  # falls back to the service provider
    assert encounter.end.hour == 11


def test_imaging_study_from_archive_is_viewable_and_synthea_metadata_is_not():
    archived = mappers.to_imaging_study(
        {
            "resourceType": "ImagingStudy",
            "id": "i1",
            "identifier": [{"system": "urn:dicom:uid", "value": "urn:oid:1.2.3.4"}],
            "status": "available",
            "started": "2013-06-28",
            "description": "MRT Kopf, FLAIR",
            "modality": [{"code": "MR"}],
            "numberOfInstances": 30,
            "endpoint": [{"reference": "Endpoint/medai-orthanc-dicomweb"}],
            "note": [{"text": "Demo-Zuordnung"}],
            "series": [{"uid": "1.2.3.4.5", "modality": {"code": "MR"}, "numberOfInstances": 30}],
        }
    )
    assert archived.viewable is True
    assert archived.study_uid == "1.2.3.4"
    assert archived.modalities == ["MR"]
    assert archived.note == "Demo-Zuordnung"

    synthea = mappers.to_imaging_study(
        {
            "resourceType": "ImagingStudy",
            "id": "i2",
            "identifier": [{"system": "urn:ietf:rfc:3986", "value": "urn:oid:1.2.840.99999999.1"}],
            "procedureCode": [{"text": "Plain X-ray of ankle region (procedure)"}],
            "series": [{"modality": {"code": "DX"}, "bodySite": {"display": "Ankle region"}}],
        }
    )
    assert synthea.viewable is False
    assert synthea.description == "Plain X-ray of ankle region (procedure)"
    assert synthea.modalities == ["DX"]  # from the series when the study lists none


def test_dates_without_time_zone_sort_together_with_zoned_ones():
    bare = mappers.parse_datetime("2013-06-28")
    zoned = mappers.parse_datetime("2018-07-07T01:53:33+00:00")
    assert bare.tzinfo is not None
    assert sorted([zoned, bare]) == [bare, zoned]
