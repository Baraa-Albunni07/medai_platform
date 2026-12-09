"""Load the PTB-XL ECGs of data/ecg/manifest.json into the FHIR server.

Usage:
    python import_ecg.py <manifest.json>

Environment:
    FHIR_BASE_URL   FHIR base URL (default http://fhir:8080/fhir)
    ECG_LIMIT       optional, load only the first N recordings of the manifest
    ECG_PATIENTS    optional, comma-separated FHIR Patient ids to link the
                    recordings to (in manifest order); default: matched by sex
                    and age, see choose_patient()
    CACHE_DIR       where downloaded recordings are kept (default /cache)

For every recording:
  1. Download header (.hea) and signal file (.dat, 500 Hz) from PhysioNet and
     check them against the SHA-256 in the manifest.
  2. Read the WFDB file (format 16: 12 interleaved little-endian int16
     channels) and check the per-channel checksums of the header.
  3. Write, in one FHIR transaction:
     - Observation "EKG study": one component per lead with the raw samples as
       SampledData (period 2 ms, factor 0.001 -> mV);
     - DiagnosticReport with the original report and the cardiologists' labels
       (SCP-ECG statements) from PTB-XL, pointing to the Observation.
     The ECG does NOT belong to that patient: the link is a labelled demo
     assignment (patient of the same sex; the recording date is moved to the
     day the patient had the age of the person recorded), written into notes.

Idempotent: both resources are written with a conditional update on the
PTB-XL ecg_id; a recording that is already linked keeps its patient and date.
Standard library only.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

FHIR = os.environ.get("FHIR_BASE_URL", "http://fhir:8080/fhir").rstrip("/")
CACHE = Path(os.environ.get("CACHE_DIR", "/cache"))
TODAY = date.today()

ECG_SYSTEM = "https://doi.org/10.13026/kfzx-aw45"  # PTB-XL 1.0.3, value: ecg_id (Observation and report)
SCP_SYSTEM = "urn:medai:ptb-xl:scp-statement"
MDC = "urn:oid:2.16.840.1.113883.6.24"  # ISO/IEEE 11073-10101
# only Synthea patients, never ones created by hand in the UI
SYNTHEA = urllib.parse.quote("https://github.com/synthetichealth/synthea|", safe="")
LOINC = "http://loinc.org"

# WFDB signal name -> (MDC code, MDC reference id, display)
LEADS = {
    "I": ("131329", "MDC_ECG_ELEC_POTL_I", "I"),
    "II": ("131330", "MDC_ECG_ELEC_POTL_II", "II"),
    "III": ("131389", "MDC_ECG_ELEC_POTL_III", "III"),
    "AVR": ("131390", "MDC_ECG_ELEC_POTL_AVR", "aVR"),
    "AVL": ("131391", "MDC_ECG_ELEC_POTL_AVL", "aVL"),
    "AVF": ("131392", "MDC_ECG_ELEC_POTL_AVF", "aVF"),
    "V1": ("131331", "MDC_ECG_ELEC_POTL_V1", "V1"),
    "V2": ("131332", "MDC_ECG_ELEC_POTL_V2", "V2"),
    "V3": ("131333", "MDC_ECG_ELEC_POTL_V3", "V3"),
    "V4": ("131334", "MDC_ECG_ELEC_POTL_V4", "V4"),
    "V5": ("131335", "MDC_ECG_ELEC_POTL_V5", "V5"),
    "V6": ("131336", "MDC_ECG_ELEC_POTL_V6", "V6"),
}


def http(method: str, url: str, body: bytes | None = None, headers: dict | None = None, timeout: int = 300):
    request = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def fhir(method: str, path: str, resource: dict | None = None) -> dict:
    body = json.dumps(resource).encode() if resource is not None else None
    headers = {"Accept": "application/fhir+json"}
    if body is not None:
        headers["Content-Type"] = "application/fhir+json"
    try:
        return json.loads(http(method, f"{FHIR}/{path}", body, headers) or b"{}")
    except urllib.error.HTTPError as err:
        sys.exit(f"FHIR {method} {path}: HTTP {err.code} {err.read()[:500]!r}")


# --- download and read --------------------------------------------------------


def fetch(url: str, attempts: int = 4) -> bytes:
    """GET with a pause before each download and growing pauses after
    failures: PhysioNet refuses connections when asked too fast."""
    for attempt in range(attempts):
        time.sleep(0.5 if attempt == 0 else 10 * attempt)
        try:
            return http("GET", url)
        except (urllib.error.URLError, TimeoutError) as err:
            if attempt == attempts - 1:
                sys.exit(f"download failed after {attempts} attempts: {url} ({err})")
            print(f"  {err}; retrying", flush=True)
    raise AssertionError("unreachable")


def download(url: str, sha256: str) -> bytes:
    """Cached download, checked against the manifest's SHA-256."""
    target = CACHE / urllib.parse.urlparse(url).path.lstrip("/")
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        data = fetch(url)
        if hashlib.sha256(data).hexdigest() != sha256:
            sys.exit(f"checksum mismatch for {url}")
        target.write_bytes(data)
    data = target.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha256:
        sys.exit(f"cached file {target} is damaged; delete it and run again")
    return data


def read_wfdb(header: str, signal: bytes) -> tuple[int, dict[str, list[int]], float]:
    """Samples per lead (raw ADC units) from a PTB-XL 500 Hz record.
    Returns (sampling rate, {lead: samples}, gain in units per mV)."""
    lines = [line for line in header.splitlines() if line and not line.startswith("#")]
    _, n_signals, rate, n_samples = lines[0].split()[:4]
    n_signals, rate, n_samples = int(n_signals), int(float(rate)), int(n_samples)
    specs = [line.split() for line in lines[1 : 1 + n_signals]]
    gains = set()
    for spec in specs:
        fmt, gain = spec[1], spec[2]
        if fmt != "16":
            raise ValueError(f"unsupported WFDB format {fmt}")
        gains.add(float(gain.split("(")[0].split("/")[0]))
        if "(0)" not in gain and "(" in gain:
            raise ValueError("non-zero baseline")
    if len(gains) != 1:
        raise ValueError("leads with different gains")
    values = struct.unpack(f"<{n_signals * n_samples}h", signal[: 2 * n_signals * n_samples])
    leads: dict[str, list[int]] = {}
    for index, spec in enumerate(specs):
        samples = list(values[index::n_signals])
        if samples[0] != int(spec[5]):
            raise ValueError(f"lead {spec[-1]}: first sample does not match the header")
        # WFDB checksum: sum of all samples, modulo 2^16
        if sum(samples) % 65536 != int(spec[6]) % 65536:
            raise ValueError(f"lead {spec[-1]}: checksum does not match the header")
        leads[spec[-1].upper()] = samples
    if set(leads) != set(LEADS):
        raise ValueError(f"unexpected leads {sorted(leads)}")
    return rate, leads, gains.pop()


def scp_descriptions() -> dict[str, str]:
    """English description of each SCP-ECG statement (PTB-XL scp_statements.csv,
    downloaded once into the cache)."""
    path = CACHE / "scp_statements.csv"
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_bytes(fetch("https://physionet.org/files/ptb-xl/1.0.3/scp_statements.csv"))
    rows = csv.DictReader(path.read_text(encoding="utf-8").splitlines())
    return {row[""]: row["description"] for row in rows}


# --- patient and date ------------------------------------------------------------


def existing(ecg_id: int) -> dict | None:
    bundle = fhir("GET", f"Observation?identifier={urllib.parse.quote(ECG_SYSTEM)}|{ecg_id}&_count=1")
    found = [e["resource"] for e in bundle.get("entry", [])]
    return found[0] if found else None


def choose_patient(sex: str, age: int, used: set[str]) -> dict:
    """A living Synthea patient of the same sex who is at least as old today as the
    person recorded, preferring those closest in age (so the moved recording
    date is recent). Stable order by id; never reuses a patient."""
    gender = {"M": "male", "F": "female"}[sex]
    youngest_born = TODAY.year - age - 1
    for extra in (5, 15, 40):
        query = (
            f"identifier={SYNTHEA}&gender={gender}&deceased=false&birthdate=le{youngest_born}-12-31"
            f"&birthdate=ge{youngest_born - extra}-01-01&_sort=_id&_count={len(used) + 20}"
        )
        for entry in fhir("GET", f"Patient?{query}").get("entry", []):
            if entry["resource"]["id"] not in used:
                return entry["resource"]
    sys.exit(f"no patient left for a {age}-year-old ({sex})")


def recording_time(patient: dict, age: int, ecg_id: int, original: str) -> str:
    """The day the patient had the recorded person's age (plus a stable offset
    within that year), at the original time of day."""
    born = date.fromisoformat(patient["birthDate"])
    try:
        day = born.replace(year=born.year + age)
    except ValueError:  # 29 February
        day = born.replace(year=born.year + age, day=28)
    day += timedelta(days=ecg_id % 300)
    day = min(day, TODAY - timedelta(days=1))
    clock = datetime.fromisoformat(original).time()
    # FHIR needs a time zone with a time of day; UTC keeps it simple
    return datetime.combine(day, clock, tzinfo=UTC).isoformat()


# --- FHIR resources --------------------------------------------------------------


def demo_note(recording: dict) -> str:
    return (
        f"Demo-Zuordnung: öffentliches EKG aus PTB-XL 1.0.3 (ecg_id {recording['ecg_id']}, "
        f"{recording['age']} Jahre, {'männlich' if recording['sex'] == 'M' else 'weiblich'}, "
        "CC BY 4.0). Es gehört nicht zu diesem synthetischen Patienten; das Aufnahmedatum "
        "wurde an dessen Alter angepasst."
    )


def build_observation(recording: dict, patient_id: str, when: str, rate: int, leads: dict, gain: float) -> dict:
    period_ms = 1000 / rate
    components = []
    for name, (code, ref, display) in LEADS.items():
        components.append(
            {
                "code": {"coding": [{"system": MDC, "code": code, "display": ref}], "text": display},
                "valueSampledData": {
                    "origin": {"value": 0, "unit": "mV", "system": "http://unitsofmeasure.org", "code": "mV"},
                    "period": period_ms,
                    "factor": 1 / gain,
                    "dimensions": 1,
                    "data": " ".join(str(v) for v in leads[name]),
                },
            }
        )
    return {
        "resourceType": "Observation",
        "identifier": [{"system": ECG_SYSTEM, "value": str(recording["ecg_id"])}],
        "status": "final",
        "category": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                        "code": "procedure",
                        "display": "Procedure",
                    }
                ]
            }
        ],
        "code": {
            "coding": [
                {"system": LOINC, "code": "11524-6", "display": "EKG study"},
                {"system": MDC, "code": "131328", "display": "MDC_ECG_ELEC_POTL"},
            ],
            "text": "12-Kanal-EKG",
        },
        "subject": {"reference": f"Patient/{patient_id}"},
        "effectiveDateTime": when,
        "note": [{"text": demo_note(recording)}],
        "component": components,
    }


def build_report(recording: dict, patient_id: str, when: str, observation_ref: str, scp: dict[str, str]) -> dict:
    return {
        "resourceType": "DiagnosticReport",
        "identifier": [{"system": ECG_SYSTEM, "value": str(recording["ecg_id"])}],
        "status": "final",
        "category": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/v2-0074",
                        "code": "EC",
                        "display": "Electrocardiac (e.g., EKG, EEC, Holter)",
                    }
                ]
            }
        ],
        "code": {
            "coding": [{"system": LOINC, "code": "11524-6", "display": "EKG study"}],
            "text": "EKG-Befund",
        },
        "subject": {"reference": f"Patient/{patient_id}"},
        "effectiveDateTime": when,
        "issued": when,
        "performer": [{"display": "Kardiologie (Originalbefund aus PTB-XL)"}],
        "result": [{"reference": observation_ref}],
        "conclusion": recording["report"],
        "conclusionCode": [
            {"coding": [{"system": SCP_SYSTEM, "code": code, "display": scp.get(code, code)}]}
            for code in recording["scp_codes"]
        ],
        "extension": [
            {
                "url": "urn:medai:extension:demo-assignment",
                "valueString": demo_note(recording),
            }
        ],
    }


def main(manifest_path: str) -> None:
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    recordings = manifest["recordings"]
    if os.environ.get("ECG_LIMIT"):
        recordings = recordings[: int(os.environ["ECG_LIMIT"])]
    fixed = [p for p in os.environ.get("ECG_PATIENTS", "").split(",") if p]
    scp = scp_descriptions()
    used: set[str] = set()

    for index, recording in enumerate(recordings):
        ecg_id = recording["ecg_id"]
        header = download(recording["files"]["hea"]["url"], recording["files"]["hea"]["sha256"]).decode()
        signal = download(recording["files"]["dat"]["url"], recording["files"]["dat"]["sha256"])
        rate, leads, gain = read_wfdb(header, signal)

        known = existing(ecg_id)
        if known:
            patient_id = known["subject"]["reference"].removeprefix("Patient/")
            when = known["effectiveDateTime"]
        else:
            if index < len(fixed):
                patient = fhir("GET", f"Patient/{fixed[index]}")
            else:
                patient = choose_patient(recording["sex"], recording["age"], used)
            patient_id = patient["id"]
            when = recording_time(patient, recording["age"], ecg_id, recording["recording_date"])
        used.add(patient_id)

        observation = build_observation(recording, patient_id, when, rate, leads, gain)
        observation_url = "urn:uuid:" + hashlib.md5(f"ecg-{ecg_id}".encode()).hexdigest()
        report = build_report(recording, patient_id, when, observation_url, scp)
        key = urllib.parse.quote(f"{ECG_SYSTEM}|{ecg_id}", safe="")
        bundle = {
            "resourceType": "Bundle",
            "type": "transaction",
            "entry": [
                {
                    "fullUrl": observation_url,
                    "resource": observation,
                    "request": {"method": "PUT", "url": f"Observation?identifier={key}"},
                },
                {
                    "resource": report,
                    "request": {"method": "PUT", "url": f"DiagnosticReport?identifier={key}"},
                },
            ],
        }
        fhir("POST", "", bundle)
        print(f"[{index + 1}/{len(recordings)}] ecg {ecg_id} ({recording['group']}) -> Patient/{patient_id}, {when[:10]}")

    print(f"done: {len(recordings)} ECGs")


if __name__ == "__main__":
    main(sys.argv[1])
