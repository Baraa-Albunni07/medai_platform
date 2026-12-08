"""Diagnostic reports of a patient (for now: laboratory panels with results).

These are the reports the P1 report explainer turns into plain language.
"""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, status

from app import mappers
from app.fhir_client import entries
from app.models import Report
from app.routers.patients import Fhir, PatientId
from app.status import belongs_to, is_entered_in_error

router = APIRouter(prefix="/patients", tags=["reports"])

LAB = "LAB"  # v2-0074 diagnostic service section


def _split(resources: list[dict]) -> tuple[list[dict], dict[str, dict]]:
    """Reports and their _include'd results (by id) from one search result."""
    reports = [r for r in resources if r.get("resourceType") == "DiagnosticReport"]
    observations = {r["id"]: r for r in resources if r.get("resourceType") == "Observation"}
    return reports, observations


@router.get("/{patient_id}/reports", response_model=list[Report])
async def get_reports(fhir: Fhir, patient_id: PatientId) -> list[Report]:
    """Laboratory reports with their results, newest first."""
    _, resources = await asyncio.gather(
        fhir.read("Patient", patient_id),
        fhir.search_all(
            "DiagnosticReport",
            {
                "patient": patient_id,
                "category": LAB,
                "_include": "DiagnosticReport:result",
                "_sort": "-date",
                "_count": 200,
            },
        ),
    )
    reports, observations = _split(resources)
    return [
        mappers.to_report(report, observations)
        for report in reports
        if not is_entered_in_error(report)
    ]


@router.get("/{patient_id}/reports/{report_id}", response_model=Report)
async def get_report(fhir: Fhir, patient_id: PatientId, report_id: PatientId) -> Report:
    """One report with its results; 404 if it belongs to another patient."""
    bundle = await fhir.search(
        "DiagnosticReport", {"_id": report_id, "_include": "DiagnosticReport:result"}
    )
    reports, observations = _split(entries(bundle))
    if not reports or not belongs_to(reports[0], patient_id) or is_entered_in_error(reports[0]):
        # Same answer for "missing" and "other patient": reveal nothing.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return mappers.to_report(reports[0], observations)
