"""Import Synthea FHIR R4 bundles into a FHIR server.

Usage:
    python import_fhir.py <bundle-dir>

Environment:
    FHIR_BASE_URL   FHIR base URL (default: http://localhost:8080/fhir)
    IMPORT_WORKERS  parallel uploads for patient bundles (default: 4)

Order matters: Synthea patient bundles reference organizations, locations and
practitioners by identifier (e.g. "Practitioner?identifier=...|123"), so the
hospitalInformation* and practitionerInformation* bundles are loaded first.

The import is idempotent: every "POST <Type>" entry is rewritten to
"PUT <Type>/<Synthea id>", so re-running updates resources instead of creating
duplicates, and resources keep stable ids across runs.

Standard library only, so it runs in a plain python image without installs.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

FHIR_BASE_URL = os.environ.get("FHIR_BASE_URL", "http://localhost:8080/fhir").rstrip("/")
WORKERS = int(os.environ.get("IMPORT_WORKERS", "4"))
REQUEST_TIMEOUT_S = 600
MAX_ATTEMPTS = 3
SUMMARY_TYPES = [
    "Patient", "Encounter", "Condition", "Observation",
    "MedicationRequest", "Procedure", "Immunization",
    "Organization", "Practitioner",
]


def make_idempotent(bundle: dict) -> dict:
    """Turn POST entries into PUT <Type>/<id> and send the bundle as a transaction.

    Synthea's hospital/practitioner files are "batch" bundles. In a batch,
    entries cannot reference each other via urn:uuid, so they become
    transactions too.
    """
    bundle["type"] = "transaction"
    for entry in bundle.get("entry", []):
        resource = entry["resource"]
        request = entry["request"]
        if request["method"] == "POST" and resource.get("id"):
            entry["request"] = {
                "method": "PUT",
                "url": f"{resource['resourceType']}/{resource['id']}",
            }
    return bundle


def drop_broken_references(node) -> int:
    """Remove conditional references Synthea occasionally writes without a value,
    e.g. "Location?identifier=https://github.com/synthetichealth/synthea|null".

    The FHIR server rejects the whole transaction for such a reference. The
    Reference keeps its display text, so the information stays readable.
    Returns how many references were removed.
    """
    removed = 0
    if isinstance(node, dict):
        reference = node.get("reference")
        if isinstance(reference, str) and "?" in reference and reference.endswith("|null"):
            del node["reference"]
            node.setdefault("display", "unbekannt")
            removed += 1
        for value in node.values():
            removed += drop_broken_references(value)
    elif isinstance(node, list):
        for item in node:
            removed += drop_broken_references(item)
    return removed


def post_bundle(path: Path) -> tuple[Path, float]:
    """Upload one bundle. Retries transient errors, raises on final failure."""
    bundle = make_idempotent(json.loads(path.read_text(encoding="utf-8")))
    removed = drop_broken_references(bundle)
    if removed:
        print(f"  warning: {path.name}: removed {removed} reference(s) without identifier")
    body = json.dumps(bundle).encode("utf-8")

    for attempt in range(1, MAX_ATTEMPTS + 1):
        started = time.monotonic()
        request = urllib.request.Request(
            FHIR_BASE_URL,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/fhir+json",
                "Accept": "application/fhir+json",
                # Only a status per entry, not every resource echoed back.
                "Prefer": "return=minimal",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_S) as response:
                response.read()
            return path, time.monotonic() - started
        except urllib.error.HTTPError as err:
            detail = describe_error(err)
            # 4xx means the bundle itself is wrong: retrying will not help.
            if err.code < 500 or attempt == MAX_ATTEMPTS:
                raise RuntimeError(f"HTTP {err.code}: {detail}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as err:
            if attempt == MAX_ATTEMPTS:
                raise RuntimeError(f"connection error: {err}") from None
        time.sleep(2**attempt)
    raise AssertionError("unreachable")


def describe_error(err: urllib.error.HTTPError) -> str:
    """Extract the first diagnostics message from an OperationOutcome."""
    try:
        outcome = json.loads(err.read())
        return outcome["issue"][0].get("diagnostics", str(outcome["issue"][0]))[:500]
    except Exception:
        return str(err.reason)


def wait_for_server(timeout_s: int = 300) -> None:
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            with urllib.request.urlopen(f"{FHIR_BASE_URL}/metadata", timeout=10):
                return
        except Exception:
            if time.monotonic() > deadline:
                sys.exit(f"FHIR server not reachable at {FHIR_BASE_URL}")
            time.sleep(5)


def count(resource_type: str) -> int:
    url = f"{FHIR_BASE_URL}/{resource_type}?_summary=count"
    with urllib.request.urlopen(url, timeout=120) as response:
        return json.load(response)["total"]


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    bundle_dir = Path(sys.argv[1])
    files = sorted(bundle_dir.glob("*.json"))
    infrastructure = [f for f in files if f.name.startswith(("hospitalInformation", "practitionerInformation"))]
    # Hospitals first: practitioner roles reference organizations and locations.
    infrastructure.sort(key=lambda f: not f.name.startswith("hospitalInformation"))
    patients = [f for f in files if f not in infrastructure]
    if not patients:
        sys.exit(f"No patient bundles found in {bundle_dir}. Run the synthea service first.")

    print(f"FHIR server: {FHIR_BASE_URL}")
    wait_for_server()
    print(f"Found {len(infrastructure)} infrastructure and {len(patients)} patient bundles.")

    started = time.monotonic()
    for path in infrastructure:
        _, seconds = post_bundle(path)
        print(f"  loaded {path.name} ({seconds:.1f}s)")

    failures: list[tuple[str, str]] = []
    done = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(post_bundle, path): path for path in patients}
        for future in as_completed(futures):
            done += 1
            try:
                future.result()
            except Exception as err:
                failures.append((futures[future].name, str(err)))
            if done % 10 == 0 or done == len(patients):
                elapsed = time.monotonic() - started
                eta = elapsed / done * (len(patients) - done)
                print(f"  [{done}/{len(patients)}] {len(failures)} failed, "
                      f"elapsed {elapsed / 60:.1f} min, ETA {eta / 60:.1f} min")

    print(f"\nImport finished in {(time.monotonic() - started) / 60:.1f} min.")
    print("Resources on server:")
    for resource_type in SUMMARY_TYPES:
        print(f"  {resource_type:<18} {count(resource_type):>8}")

    if failures:
        print(f"\n{len(failures)} bundle(s) failed:")
        for name, error in failures:
            print(f"  {name}: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
