"""The user every entry is attributed to.

Each logged-in user is represented by a FHIR Practitioner with a stable,
client-assigned id derived from their Keycloak username (e.g.
``Practitioner/medai-user-dr.demo``). It is written before the user's first
entry, so references to it resolve like any other. Nurses are Practitioners
too in FHIR; the role is recorded as the practitioner's qualification.

Entries made before authentication existed reference the former fixed demo
practitioner (``Practitioner/medai-demo-doctor``, "Dr. Demo"); they stay as
they are.
"""

from __future__ import annotations

from app.auth import User
from app.fhir_client import FhirClient


def practitioner(user: User) -> dict:
    name: dict = {"use": "official", "text": user.name}
    if user.family_name:
        name["family"] = user.family_name
    if user.given_name:
        name["given"] = [user.given_name]
    return {
        "resourceType": "Practitioner",
        "id": user.practitioner_id,
        "active": True,
        "identifier": [{"system": "urn:medai:user", "value": user.username}],
        "name": [name],
        "qualification": [{"code": {"text": user.role_label}}],
    }


def reference(user: User) -> dict:
    return {"reference": f"Practitioner/{user.practitioner_id}", "display": user.name}


class Recorder:
    """Makes sure a user's Practitioner exists before their first write.

    Remembers what it wrote per process; writes again only if name or role
    changed in Keycloak.
    """

    def __init__(self) -> None:
        self._written: dict[str, dict] = {}

    async def ensure(self, fhir: FhirClient, user: User) -> dict:
        """Returns the reference to put into the entry (recorder, author, ...)."""
        resource = practitioner(user)
        if self._written.get(user.practitioner_id) != resource:
            await fhir.update(resource)  # PUT with own id: create or overwrite
            self._written[user.practitioner_id] = resource
        return reference(user)
