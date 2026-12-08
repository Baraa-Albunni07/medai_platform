"""Patient explanations of reports (P1 report explainer).

The backend is the guard: only doctors may create, release or discard an
explanation. Creating asks the P1 module, which reads the report through
FHIR, phrases and checks the explanation, and stores it as a preliminary
DocumentReference with Provenance. Releasing and discarding change that
document here, each with a Provenance of its own: a released explanation
records who checked it and when.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Path, Request, status
from pydantic import BaseModel

from app import mappers
from app.auth import User, may_write
from app.models import Explanation
from app.recorder import Recorder
from app.routers.patients import Fhir, PatientId
from app.status import belongs_to

router = APIRouter(prefix="/patients", tags=["explanations"])

DocId = Annotated[str, Path(pattern=r"^[A-Za-z0-9\-.]{1,64}$")]
ExplanationWriter = Annotated[User, Depends(may_write("explanations"))]
PROVENANCE_ROLE = "http://terminology.hl7.org/CodeSystem/provenance-participant-type"
DATA_OPERATION = "http://terminology.hl7.org/CodeSystem/v3-DataOperation"


class ExplanationOrder(BaseModel):
    #: Written and checked in German, then translated (P1 module)
    language: Literal["de", "en", "tr", "ar", "uk"] = "de"


def get_recorder(request: Request) -> Recorder:
    return request.app.state.recorder


RecorderDep = Annotated[Recorder, Depends(get_recorder)]


@router.get("/{patient_id}/explanations", response_model=list[Explanation])
async def list_explanations(fhir: Fhir, patient_id: PatientId) -> list[Explanation]:
    """The patient's explanations, newest first (discarded ones are hidden)."""
    category = "|".join(mappers.EXPLANATION_CATEGORY)
    _, documents = await asyncio.gather(
        fhir.read("Patient", patient_id),
        fhir.search_all(
            "DocumentReference",
            {"patient": patient_id, "category": category, "_sort": "-date", "_count": 100},
        ),
    )
    return [
        mappers.to_explanation(d)
        for d in documents
        if d.get("status") != "entered-in-error" and mappers.is_explanation(d)
    ]


@router.post(
    "/{patient_id}/reports/{report_id}/explanations",
    response_model=Explanation,
    status_code=status.HTTP_201_CREATED,
)
async def create_explanation(
    request: Request,
    fhir: Fhir,
    recorder: RecorderDep,
    user: ExplanationWriter,
    patient_id: PatientId,
    report_id: DocId,
    body: ExplanationOrder | None = None,
) -> Explanation:
    """Ask the P1 module for a checked explanation of a laboratory report,
    in German or translated into the patient's language.
    422 if the explanation fails the module's checks (nothing is stored),
    503 if the language model is not available."""
    requested_by = await recorder.ensure(fhir, user)
    settings = request.app.state.settings
    try:
        response = await request.app.state.p1_http.post(
            f"{settings.p1_url}/v1/explanations",
            json={
                "patient_id": patient_id,
                "report_id": report_id,
                "language": (body or ExplanationOrder()).language,
                "requested_by": requested_by,
            },
            timeout=settings.p1_timeout_s,
        )
    except httpx.RequestError as err:
        raise HTTPException(503, "Befund-Erklärer (P1) nicht erreichbar") from err
    if response.status_code == 404:
        raise HTTPException(404, "Befund nicht gefunden")
    if response.status_code in (422, 503):
        detail = response.json()
        problems = detail.get("problems")
        message = detail.get("detail") if isinstance(detail.get("detail"), str) else None
        raise HTTPException(
            response.status_code,
            {"message": message or "Erklärung nicht möglich", "problems": problems or []},
        )
    if response.is_error:
        raise HTTPException(502, "Befund-Erklärer (P1) meldet einen Fehler")
    document_id = response.json()["document"].removeprefix("DocumentReference/")
    return mappers.to_explanation(await fhir.read("DocumentReference", document_id))


async def _own_explanation(fhir, patient_id: str, doc_id: str) -> dict:
    document = await fhir.read("DocumentReference", doc_id)
    if not belongs_to(document, patient_id) or not mappers.is_explanation(document):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    if document.get("status") == "entered-in-error":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return document


def _provenance(doc_id: str, user_ref: dict, activity: str, now: datetime) -> dict:
    return {
        "resourceType": "Provenance",
        "target": [{"reference": f"DocumentReference/{doc_id}"}],
        "recorded": now.isoformat(timespec="seconds"),
        "activity": {"coding": [{"system": DATA_OPERATION, "code": "UPDATE"}], "text": activity},
        "agent": [
            {
                "type": {"coding": [{"system": PROVENANCE_ROLE, "code": "verifier"}]},
                "who": user_ref,
            }
        ],
    }


async def _update_with_provenance(
    fhir, document: dict, user_ref: dict, activity: str, now: datetime
) -> dict:
    """Store the changed document (only if nobody changed it meanwhile) and its
    Provenance in one transaction."""
    version = (document.get("meta") or {}).get("versionId")
    updated = {k: v for k, v in document.items() if k != "meta"}
    request = {"method": "PUT", "url": f"DocumentReference/{document['id']}"}
    if version:
        request["ifMatch"] = f'W/"{version}"'
    await fhir.transaction_entries(
        [
            {"resource": updated, "request": request},
            {
                "resource": _provenance(document["id"], user_ref, activity, now),
                "request": {"method": "POST", "url": "Provenance"},
            },
        ]
    )
    return await fhir.read("DocumentReference", document["id"])


@router.post("/{patient_id}/explanations/{doc_id}/release", response_model=Explanation)
async def release_explanation(
    fhir: Fhir, recorder: RecorderDep, user: ExplanationWriter, patient_id: PatientId, doc_id: DocId
) -> Explanation:
    """A doctor checked the explanation: it becomes final and may be given to the patient."""
    document = await _own_explanation(fhir, patient_id, doc_id)
    if document.get("docStatus") == "final":
        raise HTTPException(status.HTTP_409_CONFLICT, "Die Erklärung ist bereits freigegeben.")
    user_ref = await recorder.ensure(fhir, user)
    now = datetime.now(UTC)
    document["docStatus"] = "final"
    document["authenticator"] = user_ref
    document["extension"] = [
        e for e in document.get("extension") or [] if e.get("url") != mappers.RELEASED_AT
    ] + [{"url": mappers.RELEASED_AT, "valueDateTime": now.isoformat(timespec="seconds")}]
    stored = await _update_with_provenance(
        fhir, document, user_ref, "Geprüft und für den Patienten freigegeben", now
    )
    return mappers.to_explanation(stored)


@router.post("/{patient_id}/explanations/{doc_id}/discard", status_code=status.HTTP_204_NO_CONTENT)
async def discard_explanation(
    fhir: Fhir, recorder: RecorderDep, user: ExplanationWriter, patient_id: PatientId, doc_id: DocId
) -> None:
    """Withdraw an explanation (marked entered-in-error, kept in the FHIR history)."""
    document = await _own_explanation(fhir, patient_id, doc_id)
    user_ref = await recorder.ensure(fhir, user)
    document["status"] = "entered-in-error"
    await _update_with_provenance(fhir, document, user_ref, "Verworfen", datetime.now(UTC))
