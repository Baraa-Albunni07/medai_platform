"""12-lead ECGs of a patient: the recording (Observation with SampledData)
and its written report (DiagnosticReport, category EC).

The list leaves out the samples (about 200 KB per recording); one recording
is fetched with its samples when it is opened.
"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, status

from app import mappers
from app.fhir_client import entries
from app.models import Ecg, EcgDetail
from app.routers.patients import Fhir, PatientId
from app.status import belongs_to, is_entered_in_error

router = APIRouter(prefix="/patients", tags=["ecgs"])

ECG_CODE = "http://loinc.org|11524-6"  # EKG study
EC = "EC"  # v2-0074 diagnostic service section: electrocardiac
SUMMARY_ELEMENTS = "identifier,status,code,subject,effective,note"


def _report_for(observation_id: str, reports: list[dict]) -> dict | None:
    ref = f"Observation/{observation_id}"
    for report in reports:
        # the AI analyses (K1) are reports of category EC too, but not the original
        if is_entered_in_error(report) or mappers.is_ecg_analysis(report):
            continue
        if any((r.get("reference") or "") == ref for r in report.get("result") or []):
            return report
    return None


@router.get("/{patient_id}/ecgs", response_model=list[Ecg])
async def get_ecgs(fhir: Fhir, patient_id: PatientId) -> list[Ecg]:
    """ECG recordings with their reports, newest first (without samples)."""
    _, observations, reports = await asyncio.gather(
        fhir.read("Patient", patient_id),
        fhir.search_all(
            "Observation",
            {
                "patient": patient_id,
                "code": ECG_CODE,
                "_elements": SUMMARY_ELEMENTS,
                "_sort": "-date",
                "_count": 100,
            },
        ),
        fhir.search_all(
            "DiagnosticReport",
            {"patient": patient_id, "category": EC, "_sort": "-date", "_count": 100},
        ),
    )
    ecgs = [
        mappers.to_ecg(obs, _report_for(obs["id"], reports))
        for obs in observations
        if obs.get("resourceType") == "Observation" and not is_entered_in_error(obs)
    ]
    return mappers.sort_newest_first(ecgs, "recorded")


@router.get("/{patient_id}/ecgs/{ecg_id}", response_model=EcgDetail)
async def get_ecg(fhir: Fhir, patient_id: PatientId, ecg_id: PatientId) -> EcgDetail:
    """One recording with its samples; 404 if it belongs to another patient."""
    observation, report_bundle = await asyncio.gather(
        fhir.search("Observation", {"_id": ecg_id, "code": ECG_CODE}),
        fhir.search("DiagnosticReport", {"result": f"Observation/{ecg_id}", "category": EC}),
    )
    found = entries(observation)
    if not found or not belongs_to(found[0], patient_id) or is_entered_in_error(found[0]):
        # Same answer for "missing" and "other patient": reveal nothing.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    try:
        return mappers.to_ecg_detail(found[0], _report_for(ecg_id, entries(report_bundle)))
    except (KeyError, ValueError) as err:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "ECG samples could not be read"
        ) from err
