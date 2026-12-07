from datetime import UTC, date, datetime

import pytest

from app.status import StatusNotAllowedError, apply_status, belongs_to, is_entered_in_error

NOW = datetime(2026, 12, 7, 10, 30, tzinfo=UTC)


def condition(**extra):
    return {
        "resourceType": "Condition",
        "id": "c1",
        "meta": {"versionId": "1"},
        "subject": {"reference": "Patient/p1"},
        "clinicalStatus": {"coding": [{"code": "active"}]},
        **extra,
    }


def test_resolving_a_condition_sets_abatement_date():
    updated = apply_status("conditions", condition(), "resolved", date(2026, 11, 30), NOW)
    assert updated["clinicalStatus"]["coding"][0]["code"] == "resolved"
    assert updated["abatementDateTime"] == "2026-11-30T00:00:00+00:00"
    assert "meta" not in updated


def test_reactivating_a_condition_clears_abatement():
    resolved = condition(abatementDateTime="2026-01-01T00:00:00+00:00")
    updated = apply_status("conditions", resolved, "active", None, NOW)
    assert "abatementDateTime" not in updated


def test_entered_in_error_condition_has_no_clinical_status():
    updated = apply_status("conditions", condition(), "entered-in-error", None, NOW)
    assert "clinicalStatus" not in updated  # FHIR invariant con-5
    assert updated["verificationStatus"]["coding"][0]["code"] == "entered-in-error"
    assert is_entered_in_error(updated)


def test_allergy_entered_in_error_uses_allergy_code_system():
    allergy = {"resourceType": "AllergyIntolerance", "patient": {"reference": "Patient/p1"}}
    updated = apply_status("allergies", allergy, "entered-in-error", None, NOW)
    assert "allergyintolerance-verification" in updated["verificationStatus"]["coding"][0]["system"]


def test_finishing_an_encounter_sets_period_end():
    encounter = {"resourceType": "Encounter", "status": "in-progress", "period": {"start": "x"}}
    updated = apply_status("encounters", encounter, "finished", None, NOW)
    assert updated["status"] == "finished"
    assert updated["period"] == {"start": "x", "end": "2026-12-07T10:30:00+00:00"}


def test_stopping_a_medication():
    med = {"resourceType": "MedicationRequest", "status": "active"}
    assert apply_status("medications", med, "stopped", None, NOW)["status"] == "stopped"
    assert is_entered_in_error(apply_status("medications", med, "entered-in-error", None, NOW))


def test_status_not_defined_for_the_type_is_rejected():
    with pytest.raises(StatusNotAllowedError):
        apply_status("medications", {"resourceType": "MedicationRequest"}, "resolved", None, NOW)
    with pytest.raises(StatusNotAllowedError):
        apply_status("notes", {"resourceType": "DocumentReference"}, "finished", None, NOW)


def test_belongs_to_checks_subject_or_patient_reference():
    assert belongs_to(condition(), "p1")
    assert not belongs_to(condition(), "p2")
    assert belongs_to({"patient": {"reference": "Patient/p1"}}, "p1")
    assert not belongs_to({}, "p1")
