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

    async def _get(self, url: str, params: dict[str, Any] | None = None) -> FhirResource:
        try:
            response = await self._http.get(
                url, params=params, headers={"Accept": "application/fhir+json"}
            )
        except httpx.RequestError as err:
            raise FhirUnavailableError(f"FHIR server unreachable: {err}") from err
        if response.status_code in (404, 410):
            raise FhirNotFoundError(url)
        if response.is_error:
            raise FhirError(f"FHIR server returned {response.status_code}: {response.text[:300]}")
        return response.json()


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
