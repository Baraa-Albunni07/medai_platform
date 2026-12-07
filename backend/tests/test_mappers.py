from datetime import date

from app import mappers
from tests.conftest import condition, lab, patient


def test_patient_summary_uses_official_name_and_mrn():
    summary = mappers.to_patient_summary(patient())
    assert summary.name == "Abe Ernie Rogahn"
    assert summary.family == "Rogahn"
    assert summary.mrn == "MRN-42"
    assert summary.birth_date == date(1980, 6, 15)
    assert summary.deceased is False


def test_patient_without_name_gets_placeholder():
    summary = mappers.to_patient_summary({"resourceType": "Patient", "id": "x"})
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
    series = mappers.to_lab_series(observations)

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
