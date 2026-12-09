"""AI analyses of ECGs (K1 ECG analysis module).

The backend is the guard: only doctors may request, release or discard an
analysis. Requesting asks the K1 module, which reads the ECG through FHIR,
runs the model, measures the rhythm and stores a preliminary
DiagnosticReport with one Observation per finding plus the measured heart
rate. Releasing and discarding change the report AND its Observations here,
in one transaction with a Provenance: a released analysis records which
doctor checked it and when; a discarded one stays in the FHIR history.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Path, Request, status

from app import mappers
from app.auth import User, may_write
from app.models import EcgAnalysis
from app.routers.explanations import RecorderDep
from app.routers.patients import Fhir, PatientId
from app.status import belongs_to

router = APIRouter(prefix="/patients", tags=["ecg-analyses"])

ResourceId = Annotated[str, Path(pattern=r"^[A-Za-z0-9\-.]{1,64}$")]
AnalysisWriter = Annotated[User, Depends(may_write("ecg-analyses"))]
PROVENANCE_ROLE = "http://terminology.hl7.org/CodeSystem/provenance-participant-type"
DATA_OPERATION = "http://terminology.hl7.org/CodeSystem/v3-DataOperation"
ENTERED_IN_ERROR = "entered-in-error"


@router.get("/{patient_id}/ecgs/{ecg_id}/analyses", response_model=list[EcgAnalysis])
async def list_analyses(fhir: Fhir, patient_id: PatientId, ecg_id: ResourceId) -> list[EcgAnalysis]:
    """The AI analyses of one ECG, newest first (discarded ones are hidden)."""
    category = "|".join(mappers.ECG_ANALYSIS_CATEGORY)
    _, reports = await asyncio.gather(
        fhir.read("Patient", patient_id),
        fhir.search_all(
            "DiagnosticReport",
            {"patient": patient_id, "category": category, "_sort": "-issued", "_count": 100},
        ),
    )
    analyses = [
        mappers.to_ecg_analysis(r)
        for r in reports
        if r.get("status") != ENTERED_IN_ERROR and mappers.is_ecg_analysis(r)
    ]
    return [a for a in analyses if a.ecg_id == ecg_id]


@router.post(
    "/{patient_id}/ecgs/{ecg_id}/analyses",
    response_model=EcgAnalysis,
    status_code=status.HTTP_201_CREATED,
)
async def create_analysis(
    request: Request,
    fhir: Fhir,
    recorder: RecorderDep,
    user: AnalysisWriter,
    patient_id: PatientId,
    ecg_id: ResourceId,
) -> EcgAnalysis:
    """Ask the K1 module to analyse the ECG and store the result as a
    preliminary report. 404 for an unknown ECG or another patient's,
    422 for an unreadable ECG, 503 if the module or its model is not available."""
    requested_by = await recorder.ensure(fhir, user)
    settings = request.app.state.settings
    try:
        response = await request.app.state.k1_http.post(
            f"{settings.k1_url}/v1/reports",
            json={"patient_id": patient_id, "ecg_id": ecg_id, "requested_by": requested_by},
            timeout=settings.k1_timeout_s,
        )
    except httpx.RequestError as err:
        raise HTTPException(503, "EKG-Analyse (K1) nicht erreichbar") from err
    if response.status_code == 404:
        raise HTTPException(404, "EKG nicht gefunden")
    if response.status_code in (422, 503):
        detail = response.json().get("detail")
        raise HTTPException(
            response.status_code, detail if isinstance(detail, str) else "EKG-Analyse nicht möglich"
        )
    if response.is_error:
        raise HTTPException(502, "EKG-Analyse (K1) meldet einen Fehler")
    report_id = response.json()["report"].removeprefix("DiagnosticReport/")
    return mappers.to_ecg_analysis(await fhir.read("DiagnosticReport", report_id))


async def _own_analysis(fhir, patient_id: str, report_id: str) -> dict:
    report = await fhir.read("DiagnosticReport", report_id)
    if (
        not belongs_to(report, patient_id)
        or not mappers.is_ecg_analysis(report)
        or report.get("status") == ENTERED_IN_ERROR
    ):
        # Same answer for "missing", "other patient" and "not an AI analysis"
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return report


def _put(resource: dict) -> dict:
    """A PUT entry that fails if somebody changed the resource meanwhile."""
    version = (resource.get("meta") or {}).get("versionId")
    request = {"method": "PUT", "url": f"{resource['resourceType']}/{resource['id']}"}
    if version:
        request["ifMatch"] = f'W/"{version}"'
    return {"resource": {k: v for k, v in resource.items() if k != "meta"}, "request": request}


async def _change(
    fhir, report: dict, new_status: str, user_ref: dict, activity: str, now: datetime
) -> None:
    """Set the report and all its Observations to `new_status`, with one
    Provenance naming the doctor, in one transaction."""
    refs = [r.get("reference") or "" for r in report.get("result") or []]
    observations = await asyncio.gather(
        *(fhir.read("Observation", ref.removeprefix("Observation/")) for ref in refs)
    )
    report["status"] = new_status
    for observation in observations:
        observation["status"] = new_status
    provenance = {
        "resourceType": "Provenance",
        "target": [{"reference": f"DiagnosticReport/{report['id']}"}]
        + [{"reference": ref} for ref in refs],
        "recorded": now.isoformat(timespec="seconds"),
        "activity": {"coding": [{"system": DATA_OPERATION, "code": "UPDATE"}], "text": activity},
        "agent": [
            {
                "type": {"coding": [{"system": PROVENANCE_ROLE, "code": "verifier"}]},
                "who": user_ref,
            }
        ],
    }
    await fhir.transaction_entries(
        [
            _put(report),
            *(_put(o) for o in observations),
            {"resource": provenance, "request": {"method": "POST", "url": "Provenance"}},
        ]
    )


@router.post("/{patient_id}/ecg-analyses/{report_id}/release", response_model=EcgAnalysis)
async def release_analysis(
    fhir: Fhir,
    recorder: RecorderDep,
    user: AnalysisWriter,
    patient_id: PatientId,
    report_id: ResourceId,
) -> EcgAnalysis:
    """A doctor checked the analysis: report and findings become final."""
    report = await _own_analysis(fhir, patient_id, report_id)
    if report.get("status") == "final":
        raise HTTPException(status.HTTP_409_CONFLICT, "Die Analyse ist bereits freigegeben.")
    user_ref = await recorder.ensure(fhir, user)
    now = datetime.now(UTC)
    report["resultsInterpreter"] = [user_ref]
    report["extension"] = [
        e for e in report.get("extension") or [] if e.get("url") != mappers.RELEASED_AT
    ] + [{"url": mappers.RELEASED_AT, "valueDateTime": now.isoformat(timespec="seconds")}]
    await _change(fhir, report, "final", user_ref, "KI-EKG-Analyse geprüft und freigegeben", now)
    return mappers.to_ecg_analysis(await fhir.read("DiagnosticReport", report_id))


@router.post(
    "/{patient_id}/ecg-analyses/{report_id}/discard", status_code=status.HTTP_204_NO_CONTENT
)
async def discard_analysis(
    fhir: Fhir,
    recorder: RecorderDep,
    user: AnalysisWriter,
    patient_id: PatientId,
    report_id: ResourceId,
) -> None:
    """Withdraw an analysis (report and findings marked entered-in-error, kept
    in the FHIR history). A released analysis can be withdrawn too."""
    report = await _own_analysis(fhir, patient_id, report_id)
    user_ref = await recorder.ensure(fhir, user)
    await _change(
        fhir, report, ENTERED_IN_ERROR, user_ref, "KI-EKG-Analyse verworfen", datetime.now(UTC)
    )
