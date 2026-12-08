"""Result-level filtering for CQ answers.

User parameters are applied ONLY to the result rows, never spliced into the
SPARQL/Cypher text (the catalog queries are immutable). A filter is honored
only when the target column is declared `filterable` in the catalog.
"""
from __future__ import annotations

from app.services.catalog_loader import CompetencyQuestion


def filterable_columns(cq: CompetencyQuestion) -> dict[str, str]:
    """Map declared filterable column name -> filter_entity_type."""
    return {
        col.name: (col.filter_entity_type or "")
        for col in cq.get_active_result_columns()
        if col.filterable
    }


def apply_filters(
    cq: CompetencyQuestion,
    rows: list[dict],
    filters: dict[str, str] | None,
) -> tuple[list[dict], dict[str, str], dict[str, str]]:
    """Return (rows, applied, ignored).

    applied: column -> value actually used.
    ignored: column -> reason it was not applied.
    """
    if not filters:
        return rows, {}, {}

    allowed = filterable_columns(cq)
    applied: dict[str, str] = {}
    ignored: dict[str, str] = {}
    result = rows

    for column, value in filters.items():
        if column not in allowed:
            ignored[column] = "column not filterable"
            continue
        needle = str(value).strip().lower()
        if not needle:
            continue
        applied[column] = str(value)
        result = [
            row
            for row in result
            if needle in str(row.get(column) or "").lower()
        ]

    return result, applied, ignored
