"""Status changes for documented resources.

Clinical records are never deleted. A wrong entry is marked
"entered-in-error" and stays in the version history; read endpoints hide it.
Each resource type allows only the statuses FHIR R4 defines for it.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time

from app.builders import CONDITION_CLINICAL, CONDITION_VERIFICATION

ENTERED_IN_ERROR = "entered-in-error"

ALLERGY_CLINICAL = "http://terminology.hl7.org/CodeSystem/allergyintolerance-clinical"
ALLERGY_VERIFICATION = "http://terminology.hl7.org/CodeSystem/allergyintolerance-verification"

# URL segment -> (FHIR type, allowed statuses)
STATUS_RULES: dict[str, tuple[str, set[str]]] = {
    "conditions": ("Condition", {"active", "resolved", "inactive", "remission", ENTERED_IN_ERROR}),
    "allergies": ("AllergyIntolerance", {"active", "inactive", "resolved", ENTERED_IN_ERROR}),
    "medications": (
        "MedicationRequest",
        {"active", "on-hold", "stopped", "completed", "cancelled", ENTERED_IN_ERROR},
    ),
    "encounters": ("Encounter", {"in-progress", "finished", "cancelled", ENTERED_IN_ERROR}),
    "careplans": ("CarePlan", {"active", "on-hold", "completed", "revoked", ENTERED_IN_ERROR}),
    "notes": ("DocumentReference", {"current", ENTERED_IN_ERROR}),
    "observations": ("Observation", {"final", ENTERED_IN_ERROR}),
}


class StatusNotAllowedError(ValueError):
    pass


def _when(effective: date | None, now: datetime) -> str:
    moment = datetime.combine(effective, time(0, 0), tzinfo=UTC) if effective else now
    return moment.astimezone(UTC).isoformat(timespec="seconds")


def belongs_to(resource: dict, patient_id: str) -> bool:
    """A status change may only touch resources of the patient in the URL."""
    reference = (resource.get("subject") or resource.get("patient") or {}).get("reference")
    return reference == f"Patient/{patient_id}"


def is_entered_in_error(resource: dict) -> bool:
    if resource.get("status") == ENTERED_IN_ERROR:
        return True
    codings = (resource.get("verificationStatus") or {}).get("coding") or []
    return any(c.get("code") == ENTERED_IN_ERROR for c in codings)


def apply_status(
    kind: str, resource: dict, status: str, effective: date | None, now: datetime
) -> dict:
    resource_type, allowed = STATUS_RULES[kind]
    if status not in allowed:
        raise StatusNotAllowedError(
            f"Status '{status}' ist für {resource_type} nicht erlaubt: {', '.join(sorted(allowed))}"
        )
    updated = {k: v for k, v in resource.items() if k != "meta"}

    if resource_type in ("Condition", "AllergyIntolerance"):
        clinical, verification = (
            (CONDITION_CLINICAL, CONDITION_VERIFICATION)
            if resource_type == "Condition"
            else (ALLERGY_CLINICAL, ALLERGY_VERIFICATION)
        )
        if status == ENTERED_IN_ERROR:
            # FHIR invariant con-5 / ait-2: no clinical status on an entry in error.
            updated.pop("clinicalStatus", None)
            updated["verificationStatus"] = {"coding": [{"system": verification, "code": status}]}
        else:
            updated["clinicalStatus"] = {"coding": [{"system": clinical, "code": status}]}
            if resource_type == "Condition":
                if status in ("resolved", "inactive", "remission"):
                    updated["abatementDateTime"] = _when(effective, now)
                else:
                    updated.pop("abatementDateTime", None)
        return updated

    updated["status"] = status
    if resource_type == "Encounter" and status == "finished":
        updated["period"] = {**updated.get("period", {}), "end": _when(effective, now)}
    if resource_type == "CarePlan" and status in ("completed", "revoked"):
        updated["period"] = {**updated.get("period", {}), "end": _when(effective, now)}
    return updated
