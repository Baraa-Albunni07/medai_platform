"""The user every entry is attributed to.

Until authentication exists (roadmap X1), all documentation is recorded by a
fixed demo practitioner. It is stored as a real FHIR Practitioner with a
client-assigned id, so references to it resolve like any other.
"""

from __future__ import annotations

from app.fhir_client import FhirClient

DEMO_PRACTITIONER_ID = "medai-demo-doctor"
DEMO_PRACTITIONER_NAME = "Dr. Demo"

DEMO_PRACTITIONER = {
    "resourceType": "Practitioner",
    "id": DEMO_PRACTITIONER_ID,
    "active": True,
    "identifier": [{"system": "urn:medai:practitioner", "value": DEMO_PRACTITIONER_ID}],
    "name": [
        {"use": "official", "family": "Demo", "prefix": ["Dr."], "text": DEMO_PRACTITIONER_NAME}
    ],
}


def recorder_reference() -> dict:
    return {"reference": f"Practitioner/{DEMO_PRACTITIONER_ID}", "display": DEMO_PRACTITIONER_NAME}


class Recorder:
    """Makes sure the demo practitioner exists before the first write (once per process)."""

    def __init__(self) -> None:
        self._ready = False

    async def ensure(self, fhir: FhirClient) -> None:
        if not self._ready:
            await fhir.update(DEMO_PRACTITIONER)  # PUT with own id: create or overwrite
            self._ready = True
