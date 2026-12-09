"""Minimal FHIR client: the module reads and writes only through the FHIR API."""

from __future__ import annotations

from typing import Any

import httpx

Resource = dict[str, Any]


class FhirError(Exception):
    pass


class NotFoundError(FhirError):
    pass


class FhirClient:
    def __init__(self, base_url: str, http: httpx.AsyncClient):
        self._base = base_url
        self._http = http

    async def _get(self, url: str, params: dict | None = None) -> Resource:
        try:
            # no-cache: HAPI otherwise serves searches from a 60 s cache.
            response = await self._http.get(
                url,
                params=params,
                headers={"Accept": "application/fhir+json", "Cache-Control": "no-cache"},
            )
        except httpx.HTTPError as err:
            raise FhirError(f"FHIR server unreachable: {err}") from err
        if response.status_code in (404, 410):
            raise NotFoundError(url)
        if response.status_code >= 400:
            raise FhirError(f"FHIR {response.status_code} for {url}")
        return response.json()

    async def read(self, resource_type: str, resource_id: str) -> Resource:
        return await self._get(f"{self._base}/{resource_type}/{resource_id}")

    async def transaction(self, bundle: Resource) -> list[str]:
        """POST a transaction Bundle; returns "Type/id" of every entry, in order."""
        try:
            response = await self._http.post(
                self._base,
                json=bundle,
                headers={
                    "Content-Type": "application/fhir+json",
                    "Accept": "application/fhir+json",
                },
            )
        except httpx.HTTPError as err:
            raise FhirError(f"FHIR server unreachable: {err}") from err
        if response.status_code >= 400:
            raise FhirError(
                f"FHIR transaction failed: {response.status_code} {response.text[:300]}"
            )
        # "location" looks like "Observation/123/_history/1"
        return [
            "/".join(e["response"]["location"].split("/")[:2])
            for e in response.json().get("entry", [])
        ]

    async def ping(self) -> bool:
        try:
            await self._get(f"{self._base}/metadata", {"_summary": "true"})
        except FhirError:
            return False
        return True
