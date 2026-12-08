import base64
from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from app import builders
from app.write_models import (
    CarePlanInput,
    CodedText,
    ConditionInput,
    LabInput,
    MedicationInput,
    NoteInput,
    PatientInput,
    VitalsInput,
)

NOW = datetime(2026, 12, 7, 10, 30, tzinfo=UTC)
BY = {"reference": "Practitioner/medai-user-dr.test", "display": "Dr. Test"}


def patient_input(**overrides) -> PatientInput:
    data = {
        "family": "Muster",
        "given": "Erika Maria",
        "gender": "female",
        "birth_date": "1980-05-01",
        "phone": "+49 30 1234567",
        "city": "Berlin",
        "postal_code": "10115",
        "address_line": "Hauptstr. 1",
        "marital_status": "M",
    }
    return PatientInput(**(data | overrides))


def test_patient_gets_mrn_names_and_german_language():
    patient = builders.build_patient(patient_input(), "MEDAI-0001")

    assert patient["resourceType"] == "Patient"
    assert patient["name"] == [{"use": "official", "family": "Muster", "given": ["Erika", "Maria"]}]
    assert patient["identifier"][0]["value"] == "MEDAI-0001"
    assert patient["identifier"][0]["type"]["coding"][0]["code"] == "MR"
    assert patient["communication"][0]["language"]["coding"][0]["code"] == "de"
    assert patient["address"][0] == {
        "line": ["Hauptstr. 1"],
        "city": "Berlin",
        "postalCode": "10115",
        "country": "DE",
    }


def test_patient_rejects_future_birth_date_and_unknown_fields():
    with pytest.raises(ValidationError):
        patient_input(birth_date="2999-01-01")
    with pytest.raises(ValidationError):
        patient_input(nickname="Eri")  # typo or unknown field must not be dropped silently


def test_patient_update_keeps_unmanaged_elements():
    existing = {
        "resourceType": "Patient",
        "id": "p1",
        "meta": {"versionId": "3"},
        "extension": [{"url": "http://example.org/race"}],
        "telecom": [{"system": "phone", "value": "old"}],
    }
    updated = builders.apply_patient_update(existing, patient_input(phone=None))

    assert updated["extension"] == existing["extension"]  # Synthea data survives an edit
    assert "telecom" not in updated  # cleared in the form -> removed
    assert "meta" not in updated
    assert updated["id"] == "p1"


def test_vitals_build_bp_panel_and_derive_bmi_from_latest_height():
    data = VitalsInput(systolic=128, diastolic=82, heart_rate=72, weight=80)
    observations = builders.build_vitals(data, "p1", NOW, latest_height_cm=180, by=BY)

    codes = [o["code"]["coding"][0]["code"] for o in observations]
    assert codes == ["85354-9", "8867-4", "29463-7", "39156-5"]
    panel = observations[0]
    assert [c["valueQuantity"]["value"] for c in panel["component"]] == [128, 82]
    assert observations[-1]["valueQuantity"] == {
        "value": 24.7,
        "unit": "kg/m2",
        "system": "http://unitsofmeasure.org",
        "code": "kg/m2",
    }
    assert all(o["performer"][0]["display"] == "Dr. Test" for o in observations)
    assert all(o["category"][0]["coding"][0]["code"] == "vital-signs" for o in observations)


@pytest.mark.parametrize(
    "values",
    [
        {},  # nothing measured
        {"systolic": 120},  # diastolic missing
        {"systolic": 80, "diastolic": 90},  # systolic not above diastolic
        {"heart_rate": 1200},  # typo: implausible
    ],
)
def test_vitals_validation(values):
    with pytest.raises(ValidationError):
        VitalsInput(**values)


def test_lab_takes_display_and_unit_from_catalog_and_rejects_unknown_code():
    obs = builders.build_lab(LabInput(code="4548-4", value=6.1), "p1", NOW, by=BY)
    assert obs["valueQuantity"]["unit"] == "%"
    assert obs["category"][0]["coding"][0]["code"] == "laboratory"

    with pytest.raises(builders.UnknownCodeError):
        builders.build_lab(LabInput(code="00000-0", value=1), "p1", NOW, by=BY)


def test_condition_with_catalog_code_and_with_free_text():
    coded = builders.build_condition(
        ConditionInput(condition=CodedText(code="44054006", text="x"), onset=date(2026, 1, 2)),
        "p1",
        NOW,
        by=BY,
    )
    assert coded["code"]["coding"][0]["system"] == "http://snomed.info/sct"
    assert coded["onsetDateTime"] == "2026-01-02T00:00:00+00:00"
    assert coded["recorder"]["display"] == "Dr. Test"

    free = builders.build_condition(
        ConditionInput(condition=CodedText(text="Verdacht auf Borreliose")), "p1", NOW, by=BY
    )
    assert free["code"] == {"text": "Verdacht auf Borreliose"}
    assert free["onsetDateTime"] == "2026-12-07T10:30:00+00:00"


def test_unknown_catalog_code_is_rejected():
    with pytest.raises(builders.UnknownCodeError):
        builders.build_condition(
            ConditionInput(condition=CodedText(code="999999999", text="x")), "p1", NOW, by=BY
        )


def test_medication_links_reason_condition_with_its_name():
    med = builders.build_medication(
        MedicationInput(
            medication=CodedText(text="Ibuprofen 400 mg"),
            dosage="1-0-1",
            reason_condition_id="c1",
        ),
        "p1",
        NOW,
        reason_display="Arthrose",
        by=BY,
    )
    assert med["status"] == "active"
    assert med["reasonReference"] == [{"reference": "Condition/c1", "display": "Arthrose"}]
    assert med["dosageInstruction"] == [{"text": "1-0-1"}]
    assert med["requester"]["display"] == "Dr. Test"


def test_careplan_with_activities_and_period():
    plan = builders.build_careplan(
        CarePlanInput(
            title="Diabetes-Einstellung",
            activities=[CodedText(text="Ernährungsberatung"), CodedText(text="HbA1c in 3 Monaten")],
            start=date(2026, 12, 1),
            end=date(2027, 3, 1),
            condition_ids=["c1"],
        ),
        "p1",
        NOW,
        by=BY,
    )
    assert plan["title"] == "Diabetes-Einstellung"
    assert [a["detail"]["code"]["text"] for a in plan["activity"]] == [
        "Ernährungsberatung",
        "HbA1c in 3 Monaten",
    ]
    assert plan["period"] == {
        "start": "2026-12-01T00:00:00+00:00",
        "end": "2027-03-01T00:00:00+00:00",
    }
    assert plan["addresses"] == [{"reference": "Condition/c1"}]


def test_note_text_is_stored_as_utf8_attachment():
    note = builders.build_note(
        NoteInput(title="Visite", text="Patientin beschwerdefrei. Weiter wie bisher – Ä Ö Ü"),
        "p1",
        NOW,
        by=BY,
    )
    data = note["content"][0]["attachment"]["data"]
    assert base64.b64decode(data).decode("utf-8").endswith("Ä Ö Ü")
    assert note["type"]["coding"][0]["code"] == "11506-3"  # progress note
    assert note["status"] == "current"
