"""Minimal async client for the FHIR R4 REST API.

All clinical data access goes through this class: the backend never talks to
the database behind the FHIR server (see architecture rules in CLAUDE.md).
"""

from __future__ import annotations

from typing import Any

import httpx

FhirResource = dict[str, Any]


class FhirError(Exception):
    """The FHIR server answered with an unexpected error."""


class FhirNotFoundError(FhirError):
    """The requested resource does not exist (404) or was deleted (410)."""


class FhirUnavailableError(FhirError):
    """The FHIR server could not be reached."""


class FhirRejectedError(FhirError):
    """The FHIR server refused a write (400/422): the resource is invalid."""


class FhirConflictError(FhirError):
    """The resource changed since it was read (409/412): reload and retry."""


class FhirClient:
    def __init__(self, base_url: str, http: httpx.AsyncClient) -> None:
        self._base_url = base_url.rstrip("/")
        self._http = http

    async def read(self, resource_type: str, resource_id: str) -> FhirResource:
        """GET [base]/[type]/[id]"""
        return await self._get(f"{self._base_url}/{resource_type}/{resource_id}")

    async def search(self, resource_type: str, params: dict[str, Any]) -> FhirResource:
        """One page of search results, as a FHIR searchset Bundle."""
        return await self._get(f"{self._base_url}/{resource_type}", params=params)

    async def search_all(
        self, resource_type: str, params: dict[str, Any], max_pages: int = 50
    ) -> list[FhirResource]:
        """All matching resources, following the Bundle's "next" links.

        max_pages is a safety net against unbounded result sets.
        """
        bundle = await self.search(resource_type, params)
        resources = entries(bundle)
        for _ in range(max_pages - 1):
            next_url = next_link(bundle)
            if next_url is None:
                break
            bundle = await self._get(next_url)
            resources.extend(entries(bundle))
        return resources

    async def ping(self) -> bool:
        try:
            await self._get(f"{self._base_url}/metadata", params={"_summary": "true"})
        except FhirError:
            return False
        return True

    # --- writes ------------------------------------------------------------

    async def create(self, resource: FhirResource) -> FhirResource:
        """POST [base]/[type]: the server assigns the id. Returns the stored resource."""
        url = f"{self._base_url}/{resource['resourceType']}"
        return await self._send("POST", url, resource)

    async def update(self, resource: FhirResource, version: str | None = None) -> FhirResource:
        """PUT [base]/[type]/[id]. With a version, the write only succeeds if nobody
        changed the resource in between (optimistic locking via If-Match)."""
        url = f"{self._base_url}/{resource['resourceType']}/{resource['id']}"
        headers = {"If-Match": f'W/"{version}"'} if version else {}
        return await self._send("PUT", url, resource, headers)

    async def transaction(self, resources: list[FhirResource]) -> list[str]:
        """Create several resources atomically: all are stored, or none.

        Returns the new ids in input order.
        """
        bundle = {
            "resourceType": "Bundle",
            "type": "transaction",
            "entry": [
                {"resource": r, "request": {"method": "POST", "url": r["resourceType"]}}
                for r in resources
            ],
        }
        response = await self._send("POST", self._base_url, bundle)
        # "location" looks like "Observation/123/_history/1"
        return [e["response"]["location"].split("/")[1] for e in response.get("entry", [])]

    async def transaction_entries(self, entries: list[FhirResource]) -> list[str]:
        """A transaction of prepared entries (each with "resource" and "request",
        e.g. a PUT with "ifMatch"). Returns "Type/id" of every entry, in order.
        A version conflict fails the whole transaction (FhirConflictError)."""
        bundle = {"resourceType": "Bundle", "type": "transaction", "entry": entries}
        response = await self._send("POST", self._base_url, bundle)
        return [
            "/".join(e["response"]["location"].split("/")[:2]) for e in response.get("entry", [])
        ]

    # --- transport ---------------------------------------------------------

    async def _get(self, url: str, params: dict[str, Any] | None = None) -> FhirResource:
        try:
            response = await self._http.get(
                url,
                params=params,
                headers={
                    "Accept": "application/fhir+json",
                    # HAPI reuses identical search results for up to 60 s by default.
                    # A clinical record must show an entry right after it is saved.
                    "Cache-Control": "no-cache",
                },
            )
        except httpx.RequestError as err:
            raise FhirUnavailableError(f"FHIR server unreachable: {err}") from err
        return _checked(response, url)

    async def _send(
        self, method: str, url: str, body: FhirResource, headers: dict[str, str] | None = None
    ) -> FhirResource:
        try:
            response = await self._http.request(
                method,
                url,
                json=body,
                headers={
                    "Content-Type": "application/fhir+json",
                    "Accept": "application/fhir+json",
                    "Prefer": "return=representation",
                    **(headers or {}),
                },
            )
        except httpx.RequestError as err:
            raise FhirUnavailableError(f"FHIR server unreachable: {err}") from err
        return _checked(response, url)


def _checked(response: httpx.Response, url: str) -> FhirResource:
    if response.status_code in (404, 410):
        raise FhirNotFoundError(url)
    if response.status_code in (409, 412):
        raise FhirConflictError(_diagnostics(response))
    if response.status_code in (400, 422):
        raise FhirRejectedError(_diagnostics(response))
    if response.is_error:
        raise FhirError(f"FHIR server returned {response.status_code}: {response.text[:300]}")
    return response.json()


def _diagnostics(response: httpx.Response) -> str:
    """First diagnostics message of an OperationOutcome, else the raw text."""
    try:
        return response.json()["issue"][0].get("diagnostics", "")[:500]
    except (ValueError, KeyError, IndexError):
        return response.text[:500]


def entries(bundle: FhirResource) -> list[FhirResource]:
    """Resources of a Bundle, skipping OperationOutcome entries HAPI may add."""
    return [
        entry["resource"]
        for entry in bundle.get("entry", [])
        if entry.get("resource", {}).get("resourceType") != "OperationOutcome"
    ]


def next_link(bundle: FhirResource) -> str | None:
    for link in bundle.get("link", []):
        if link.get("relation") == "next":
            return link.get("url")
    return None
