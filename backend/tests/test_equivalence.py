"""Phase 2: SPARQL (Fuseki) vs Cypher (Neo4j) equivalence tests.

The original SPARQL is the oracle. For each active CQ, run both and assert
the result sets are identical after normalization (ignore row order, datatype
and language tags).

Skipped when Fuseki or Neo4j is not reachable / not configured.
"""
from __future__ import annotations

import pytest
import httpx

from app.config import FUSEKI_QUERY_URL, FUSEKI_TIMEOUT_SECONDS
from app.services.catalog_loader import load_catalog
from app.services import cypher_executor
from app.services.result_normalizer import (
    column_names_from_sparql,
    normalize_cypher,
    normalize_sparql,
)


def _fuseki_reachable() -> bool:
    if not FUSEKI_QUERY_URL:
        return False
    try:
        with httpx.Client(timeout=3.0) as client:
            client.get(FUSEKI_QUERY_URL.replace("/query", "/"), timeout=3.0)
        return True
    except Exception:
        return False


def _neo4j_reachable() -> bool:
    if not cypher_executor.is_configured():
        return False
    try:
        cypher_executor.execute_cypher("RETURN 1 AS ok")
        return True
    except Exception:
        return False


@pytest.fixture(scope="session")
def catalog():
    return load_catalog()


def _run_sparql(query: str) -> dict:
    with httpx.Client(timeout=FUSEKI_TIMEOUT_SECONDS) as client:
        resp = client.post(
            FUSEKI_QUERY_URL,
            content=query,
            headers={
                "Content-Type": "application/sparql-query",
                "Accept": "application/sparql-results+json",
            },
        )
    resp.raise_for_status()
    return resp.json()


@pytest.mark.skipif(not _fuseki_reachable(), reason="Fuseki not reachable")
@pytest.mark.skipif(not _neo4j_reachable(), reason="Neo4j not configured/reachable")
@pytest.mark.parametrize("cq_id", [f"CQ_{i:02d}" for i in range(1, 15)])
def test_cq_equivalence(catalog, cq_id):
    cq = catalog.get_cq(cq_id)
    assert cq is not None and cq.is_active()

    sparql = cq.get_active_sparql()
    cypher = cq.get_active_cypher()
    assert cypher, f"{cq_id}: no Cypher defined"

    payload = _run_sparql(sparql)
    columns = column_names_from_sparql(payload)
    sparql_rows = normalize_sparql(payload.get("results", {}).get("bindings", []), columns)

    cypher_records = cypher_executor.execute_cypher(cypher)
    cypher_rows = normalize_cypher(cypher_records, columns)

    only_sparql = sparql_rows - cypher_rows
    only_cypher = cypher_rows - sparql_rows
    assert not only_sparql and not only_cypher, (
        f"{cq_id} mismatch. columns={columns}\n"
        f"rows only in SPARQL ({len(only_sparql)}): {list(only_sparql)[:5]}\n"
        f"rows only in Cypher ({len(only_cypher)}): {list(only_cypher)[:5]}"
    )