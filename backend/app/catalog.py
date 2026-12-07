"""Code catalogs for data entry (built by scripts/build_catalogs.py).

Each catalog lists the codes found in the Synthea data, most frequent first.
Search matches every word of the query against the display text.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

CATALOG_DIR = Path(__file__).parent / "catalogs"

CatalogName = Literal[
    "conditions", "medications", "allergies", "labs", "encounter_types", "careplan_activities"
]


class CatalogItem(BaseModel):
    system: str
    code: str
    display: str
    count: int
    unit: str | None = None


@cache
def load(name: CatalogName) -> tuple[CatalogItem, ...]:
    raw = json.loads((CATALOG_DIR / f"{name}.json").read_text(encoding="utf-8"))
    return tuple(CatalogItem(**item) for item in raw)


def lookup(name: CatalogName, code: str) -> CatalogItem | None:
    return next((item for item in load(name) if item.code == code), None)


def search(name: CatalogName, query: str, limit: int = 20) -> list[CatalogItem]:
    """Items whose display contains every word of the query (case-insensitive).

    Ranking: display starts with the query > word match; then by frequency.
    An empty query returns the most frequent codes.
    """
    words = query.lower().split()
    items = load(name)
    if not words:
        return list(items[:limit])
    matches = [item for item in items if all(w in item.display.lower() for w in words)]
    prefix = query.lower().strip()
    matches.sort(key=lambda item: (not item.display.lower().startswith(prefix), -item.count))
    return matches[:limit]
