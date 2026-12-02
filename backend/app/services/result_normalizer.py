"""Normalize SPARQL and Cypher result rows for equivalence comparison.

SPARQL: [{"var": {"type": "uri"|"literal"|"typed-literal", "value": "...", "datatype":..., "xml:lang":...}}]
Cypher: [{"var": value}]  where value may be str/int/float/None/list.

Normalization rules:
- Extract .value for SPARQL bindings; keep native for Cypher.
- Convert everything to a trimmed string; None -> None.
- Ignore datatype/lang tags (compare lexical values only).
- Floats: normalize numeric formatting.
"""
from __future__ import annotations

import re
from typing import Any

# Drop sub-second precision (Neo4j stores nanoseconds, SPARQL STR() gives seconds)
_DT_FRACTION = re.compile(r"(T\d{2}:\d{2}:\d{2})\.\d+")


def _to_scalar(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        # Normalize trailing zeros: 6.0 -> "6", 6.50 -> "6.5"
        if value.is_integer():
            return str(int(value))
        return repr(value)
    text = str(value).strip()
    # Normalize ISO datetime sub-second fractions to second precision
    return _DT_FRACTION.sub(r"\1", text)


def normalize_sparql(bindings: list[dict], columns: list[str]) -> set[tuple]:
    rows = set()
    for b in bindings:
        row = []
        for col in columns:
            cell = b.get(col)
            row.append(_to_scalar(cell.get("value")) if cell else None)
        rows.add(tuple(row))
    return rows


def normalize_cypher(records: list[dict], columns: list[str]) -> set[tuple]:
    rows = set()
    for r in records:
        row = []
        for col in columns:
            v = r.get(col)
            # Neo4j may return temporal types; stringify
            row.append(_to_scalar(v))
        rows.add(tuple(row))
    return rows


def column_names_from_sparql(payload: dict) -> list[str]:
    return payload.get("head", {}).get("vars", [])