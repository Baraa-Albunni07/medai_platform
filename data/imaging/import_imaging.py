"""Load public MRI studies into Orthanc and link them to patients via FHIR.

Usage:
    python import_imaging.py <manifest.json>

Environment:
    ORTHANC_URL        Orthanc base URL (default http://orthanc:8042)
    ORTHANC_USERNAME   Orthanc login
    ORTHANC_PASSWORD
    FHIR_BASE_URL      FHIR base URL (default http://fhir:8080/fhir)
    IMAGING_VISITS     optional, load only the first N examinations of the manifest
    IMAGING_PATIENTS   optional, comma-separated FHIR Patient ids to link the
                       examinations to (in manifest order); default: matched by
                       sex and age, see choose_patient()
    CACHE_DIR          where downloaded series are kept (default /cache)

Steps:
  1. Download each series of the manifest from The Cancer Imaging Archive
     (TCIA NBIA API, public collection, no login) and cache the ZIP.
  2. Upload every DICOM instance to Orthanc (REST API, POST /instances).
  3. For every DICOM study, create or update a FHIR ImagingStudy that points to
     a patient of the same sex who had about the same age at the study date.
     The images do NOT belong to that patient: the link is a labelled demo
     assignment, written into ImagingStudy.note.

Idempotent: Orthanc ignores instances it already has, and ImagingStudy is
written with a conditional update on the Study Instance UID.
Standard library only.
"""

from __future__ import annotations

import base64
import io
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

TCIA = "https://services.cancerimagingarchive.net/nbia-api/services/v1"
ORTHANC = os.environ.get("ORTHANC_URL", "http://orthanc:8042").rstrip("/")
FHIR = os.environ.get("FHIR_BASE_URL", "http://fhir:8080/fhir").rstrip("/")
CACHE = Path(os.environ.get("CACHE_DIR", "/cache"))
ENDPOINT_ID = "medai-orthanc-dicomweb"

_login = f"{os.environ.get('ORTHANC_USERNAME', '')}:{os.environ.get('ORTHANC_PASSWORD', '')}"
ORTHANC_AUTH = {"Authorization": "Basic " + base64.b64encode(_login.encode()).decode()}


def http(method: str, url: str, body: bytes | None = None, headers: dict | None = None, timeout: int = 600):
    request = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def fhir(method: str, path: str, resource: dict | None = None) -> dict:
    body = json.dumps(resource).encode() if resource is not None else None
    raw = http(
        method,
        f"{FHIR}/{path}",
        body,
        {"Content-Type": "application/fhir+json", "Accept": "application/fhir+json", "Cache-Control": "no-cache"},
    )
    return json.loads(raw) if raw else {}


# --- 1. download -------------------------------------------------------------


def download_series(series_uid: str) -> bytes:
    CACHE.mkdir(parents=True, exist_ok=True)
    cached = CACHE / f"{series_uid}.zip"
    if cached.exists() and cached.stat().st_size > 0:
        return cached.read_bytes()
    url = f"{TCIA}/getImage?{urllib.parse.urlencode({'SeriesInstanceUID': series_uid})}"
    for attempt in range(1, 4):
        try:
            data = http("GET", url, timeout=900)
            zipfile.ZipFile(io.BytesIO(data)).testzip()  # fail early on a truncated download
            cached.write_bytes(data)
            return data
        except (urllib.error.URLError, TimeoutError, zipfile.BadZipFile) as err:
            print(f"    download attempt {attempt} failed: {err}")
    sys.exit(f"Could not download series {series_uid} from TCIA")


# --- 2. upload to Orthanc ----------------------------------------------------


def upload_series(zip_bytes: bytes) -> int:
    uploaded = 0
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
        for name in archive.namelist():
            if not name.lower().endswith(".dcm"):
                continue
            http("POST", f"{ORTHANC}/instances", archive.read(name), {**ORTHANC_AUTH, "Content-Type": "application/dicom"})
            uploaded += 1
    return uploaded


def orthanc_study(study_uid: str) -> dict:
    query = json.dumps({"Level": "Study", "Query": {"StudyInstanceUID": study_uid}, "Expand": True}).encode()
    found = json.loads(http("POST", f"{ORTHANC}/tools/find", query, {**ORTHANC_AUTH, "Content-Type": "application/json"}))
    if not found:
        sys.exit(f"Study {study_uid} not found in Orthanc after upload")
    return found[0]


# --- 3. FHIR -----------------------------------------------------------------


def dicom_demographics(study_uid: str) -> tuple[str | None, int | None]:
    """Sex ("M"/"F") and age in years at the study date, from the DICOM header."""
    study = orthanc_study(study_uid)
    instance = json.loads(http("GET", f"{ORTHANC}/studies/{study['ID']}/instances", headers=ORTHANC_AUTH))[0]
    tags = json.loads(http("GET", f"{ORTHANC}/instances/{instance['ID']}/simplified-tags", headers=ORTHANC_AUTH))
    age = tags.get("PatientAge", "")  # e.g. "049Y"
    years = int(age[:3]) if len(age) == 4 and age[:3].isdigit() and age.endswith("Y") else None
    return tags.get("PatientSex") or None, years


def choose_patient(sex: str | None, age: int | None, study_date: str, used: set[str]) -> str:
    """A patient of the same sex who was about as old at the study date as the
    person in the images, so record and viewer agree (stable order by id).
    Widens the age window step by step; never reuses a patient."""
    gender = {"M": "male", "F": "female"}.get(sex or "")
    year = int(study_date[:4]) if study_date[:4].isdigit() else None
    queries = []
    if gender and age is not None and year:
        for window in (3, 8, 15):
            born = year - age
            queries.append(f"gender={gender}&birthdate=ge{born - window}-01-01&birthdate=le{born + window}-12-31")
    if gender:
        queries.append(f"gender={gender}&birthdate=le2005-01-01")
    queries.append("birthdate=le2005-01-01")
    for query in queries:
        bundle = fhir("GET", f"Patient?{query}&_sort=_id&_count={len(used) + 20}&_elements=id")
        for entry in bundle.get("entry", []):
            if entry["resource"]["id"] not in used:
                return entry["resource"]["id"]
    sys.exit("Not enough patients in the FHIR server to link the imaging studies to")


def ensure_endpoint() -> None:
    fhir(
        "PUT",
        f"Endpoint/{ENDPOINT_ID}",
        {
            "resourceType": "Endpoint",
            "id": ENDPOINT_ID,
            "status": "active",
            "name": "MedAI Orthanc DICOMweb",
            "connectionType": {
                "system": "http://terminology.hl7.org/CodeSystem/endpoint-connection-type",
                "code": "dicom-wado-rs",
            },
            "payloadType": [{"text": "DICOM"}],
            "payloadMimeType": ["application/dicom"],
            "address": f"{ORTHANC}/dicom-web",
        },
    )


def fhir_date(dicom_date: str | None, fallback: str) -> str:
    if dicom_date and len(dicom_date) == 8:
        return f"{dicom_date[:4]}-{dicom_date[4:6]}-{dicom_date[6:]}"
    return fallback


def imaging_study(series: dict, visit: dict, manifest: dict, study: dict, patient_id: str) -> dict:
    tags = study.get("MainDicomTags", {})
    instances = series["image_count"]
    note = (
        f"Demo-Zuordnung: öffentliche, anonymisierte Bilddaten aus TCIA {manifest['collection']} "
        f"({manifest['license']}, {manifest['collection_uri']}), dort Patient {visit['tcia_patient_id']}. "
        "Die Bilder stammen nicht von diesem Patienten."
    )
    return {
        "resourceType": "ImagingStudy",
        "identifier": [{"system": "urn:dicom:uid", "value": f"urn:oid:{series['study_instance_uid']}"}],
        "status": "available",
        "modality": [{"system": "http://dicom.nema.org/resources/ontology/DCM", "code": "MR"}],
        "subject": {"reference": f"Patient/{patient_id}"},
        "started": fhir_date(tags.get("StudyDate"), visit["study_date"]),
        "endpoint": [{"reference": f"Endpoint/{ENDPOINT_ID}"}],
        "numberOfSeries": 1,
        "numberOfInstances": instances,
        "description": f"MRT Kopf, {series['label']}",
        "note": [{"text": note}],
        "series": [
            {
                "uid": series["series_instance_uid"],
                "modality": {"system": "http://dicom.nema.org/resources/ontology/DCM", "code": "MR"},
                "description": series["description"],
                "numberOfInstances": instances,
                "bodySite": {"system": "http://snomed.info/sct", "code": "12738006", "display": "Brain structure"},
            }
        ],
    }


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    manifest = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    limit = int(os.environ.get("IMAGING_VISITS") or 0)
    visits = manifest["visits"][:limit] if limit > 0 else manifest["visits"]
    override = [p.strip() for p in os.environ.get("IMAGING_PATIENTS", "").split(",") if p.strip()]
    ensure_endpoint()
    print(f"Collection {manifest['collection']} ({manifest['license']}), {len(visits)} examinations")

    used: set[str] = set()
    for index, visit in enumerate(visits):
        uploaded = {}
        for series in visit["series"]:
            uploaded[series["label"]] = upload_series(download_series(series["series_instance_uid"]))
        sex, age = dicom_demographics(visit["series"][0]["study_instance_uid"])
        if index < len(override):
            patient_id = override[index]
        else:
            patient_id = choose_patient(sex, age, visit["study_date"], used)
        used.add(patient_id)
        print(f"{visit['tcia_patient_id']} ({visit['study_date']}, {sex or '?'}, {age if age is not None else '?'} y) "
              f"-> Patient/{patient_id}")
        for series in visit["series"]:
            study = orthanc_study(series["study_instance_uid"])
            resource = imaging_study(series, visit, manifest, study, patient_id)
            identifier = urllib.parse.quote(f"urn:dicom:uid|urn:oid:{series['study_instance_uid']}", safe="")
            stored = fhir("PUT", f"ImagingStudy?identifier={identifier}", resource)
            print(f"  {series['label']:<6} {uploaded[series['label']]:>4} images -> Orthanc, "
                  f"FHIR ImagingStudy/{stored.get('id')}")

    stats = json.loads(http("GET", f"{ORTHANC}/statistics", headers=ORTHANC_AUTH))
    print(f"Orthanc now holds {stats['CountStudies']} studies, {stats['CountInstances']} images "
          f"({stats['TotalDiskSizeMB']} MB).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
