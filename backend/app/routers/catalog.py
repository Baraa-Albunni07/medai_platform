"""Code catalogs for data entry forms (autocomplete)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app import catalog
from app.catalog import CatalogItem, CatalogName

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("/{name}", response_model=list[CatalogItem])
async def search_catalog(
    name: CatalogName,
    q: Annotated[str, Query(max_length=100)] = "",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[CatalogItem]:
    """Codes matching every word of `q`, most frequent first."""
    return catalog.search(name, q, limit)
