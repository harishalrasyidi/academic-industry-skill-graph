"""Read-only Neo4j Cypher executor for CQ queries."""
from __future__ import annotations

from typing import Any

from neo4j import GraphDatabase
from neo4j.exceptions import Neo4jError, ServiceUnavailable

from app.config import (
    NEO4J_DATABASE,
    NEO4J_PASSWORD,
    NEO4J_TIMEOUT_SECONDS,
    NEO4J_URI,
    NEO4J_USER,
)


class CypherError(Exception):
    def __init__(self, message: str):
        super().__init__(message)


def is_configured() -> bool:
    return bool(NEO4J_URI and NEO4J_PASSWORD)


_driver = None


def _get_driver():
    global _driver
    if _driver is None:
        _driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    return _driver


def close_driver() -> None:
    """Close the shared Neo4j driver if initialized."""
    global _driver
    if _driver is not None:
        _driver.close()
        _driver = None


def execute_cypher(cypher: str, params: dict[str, Any] | None = None) -> list[dict]:
    """Execute a read-only Cypher query and return rows as list of dicts."""
    if not is_configured():
        raise CypherError("NEO4J_PASSWORD belum dikonfigurasi.")
    driver = _get_driver()
    try:
        with driver.session(database=NEO4J_DATABASE, default_access_mode="READ") as session:
            result = session.run(cypher, params or {}, timeout=NEO4J_TIMEOUT_SECONDS)
            return [record.data() for record in result]
    except ServiceUnavailable as exc:
        raise CypherError(f"Neo4j tidak dapat dihubungi: {exc}") from exc
    except Neo4jError as exc:
        raise CypherError(f"Neo4j menolak query: {exc}") from exc