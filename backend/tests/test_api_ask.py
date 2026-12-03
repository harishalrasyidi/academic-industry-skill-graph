"""API tests for /api/cq, /api/cq/{id} and /api/ask (executors mocked)."""
import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(main.app)


def _sparql_payload(rows: list[dict]) -> dict:
    columns = list(rows[0].keys()) if rows else []
    return {
        "head": {"vars": columns},
        "results": {
            "bindings": [
                {col: {"type": "literal", "value": str(val)} for col, val in row.items()}
                for row in rows
            ]
        },
    }


def test_list_cqs(client):
    resp = client.get("/api/cq")
    assert resp.status_code == 200
    ids = {cq["cq_id"] for cq in resp.json()}
    assert "CQ_01" in ids and "CQ_15" in ids


def test_get_cq_ok(client):
    resp = client.get("/api/cq/CQ_08")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "active"
    assert body["sparql"] and body["cypher"]
    assert body["result_columns"]


def test_get_cq_missing(client):
    assert client.get("/api/cq/CQ_99").status_code == 404


def test_ask_classifies_and_executes(client, monkeypatch):
    monkeypatch.setattr(main, "execute_cypher", lambda q, params=None: [{"x": 1}])
    resp = client.post("/api/ask", json={"query": "mapping PEO ke PLO", "output": "cypher"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["cq_id"] == "CQ_08"
    assert body["executed"] is True
    assert body["query"] == main._catalog.get_cq("CQ_08").get_active_cypher()
    assert body["sparql"] and body["cypher"]
    assert body["rows"] == [{"x": 1}]


def test_ask_uses_sparql_when_requested(client, monkeypatch):
    async def fake_sparql(q):
        return _sparql_payload([{"a": 1}, {"a": 2}])

    monkeypatch.setattr(main, "execute_sparql", fake_sparql)
    resp = client.post("/api/ask", json={"query": "mapping PEO ke PLO", "output": "sparql"})
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["rows"]) == 2
    assert body["columns"] == ["a"]


def test_ask_applies_filterable_column(client, monkeypatch):
    rows = [{"programName": "Informatika"}, {"programName": "Ekonomi"}]
    monkeypatch.setattr(main, "execute_cypher", lambda q, params=None: rows)
    resp = client.post(
        "/api/ask",
        json={"query": "apa nama prodi beserta visi misi", "output": "cypher", "filters": {"programName": "info"}},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["cq_id"] == "CQ_01"
    assert [r["programName"] for r in body["rows"]] == ["Informatika"]


def test_ask_ignores_non_filterable_column(client, monkeypatch):
    rows = [{"programName": "X", "programVision": "Vision A"}]
    monkeypatch.setattr(main, "execute_cypher", lambda q, params=None: rows)
    resp = client.post(
        "/api/ask",
        json={"query": "apa nama prodi beserta visi misi", "output": "cypher", "filters": {"programVision": "nope"}},
    )
    body = resp.json()
    # Not filterable -> ignored, all rows returned unchanged.
    assert len(body["rows"]) == 1
    assert "diabaikan" in body["message"]


def test_ask_explicit_cq_id_bypasses_classifier(client, monkeypatch):
    monkeypatch.setattr(main, "execute_cypher", lambda q, params=None: [{"x": 1}])
    resp = client.post("/api/ask", json={"query": "", "cq_id": "CQ_10", "output": "cypher"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["cq_id"] == "CQ_10"
    assert body["query"] == main._catalog.get_cq("CQ_10").get_active_cypher()


def test_ask_explicit_cq_id_case_insensitive(client, monkeypatch):
    monkeypatch.setattr(main, "execute_cypher", lambda q, params=None: [])
    resp = client.post("/api/ask", json={"query": "", "cq_id": "cq_13"})
    assert resp.status_code == 200
    assert resp.json()["cq_id"] == "CQ_13"


def test_ask_explicit_cq15_returns_query(client, monkeypatch):
    monkeypatch.setattr(main, "execute_cypher", lambda q, params=None: [])
    resp = client.post("/api/ask", json={"query": "", "cq_id": "CQ_15", "output": "cypher"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["cq_id"] == "CQ_15"
    assert body["query"] == main._catalog.get_cq("CQ_15").get_active_cypher()


def test_ask_empty_query_without_cq_id(client):
    resp = client.post("/api/ask", json={"query": ""})
    assert resp.status_code == 200
    assert resp.json()["cq_id"] is None


def test_ask_low_confidence_returns_suggestions(client):
    resp = client.post("/api/ask", json={"query": "qwerty zxcv asdf"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["cq_id"] is None
    assert body["top3"]


def test_ask_cq15_now_active(client, monkeypatch):
    monkeypatch.setattr(main, "execute_cypher", lambda q, params=None: [])
    resp = client.post("/api/ask", json={"query": "performance indicator dan assessment per PLO", "output": "cypher"})
    assert resp.status_code == 200
    assert resp.json()["cq_id"] == "CQ_15"


def test_ask_returns_query_when_db_unconfigured(client, monkeypatch):
    from app.services.cypher_executor import CypherError

    def boom(q, params=None):
        raise CypherError("NEO4J_PASSWORD belum dikonfigurasi.")

    monkeypatch.setattr(main, "execute_cypher", boom)
    resp = client.post("/api/ask", json={"query": "mapping PEO ke PLO", "output": "cypher"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["cq_id"] == "CQ_08"
    assert body["executed"] is False
    assert body["query"] and body["cypher"] and body["sparql"]
    assert body["rows"] == []
    # No internal detail (env var name, driver message) leaks to the user.
    assert "NEO4J_PASSWORD" not in body["message"]
    assert "tidak dikonfigurasi" not in body["message"]


def test_ask_unexpected_executor_error_still_returns_query(client, monkeypatch):
    def boom(q, params=None):
        raise RuntimeError("boom")

    monkeypatch.setattr(main, "execute_cypher", boom)
    resp = client.post("/api/ask", json={"query": "mapping PEO ke PLO", "output": "cypher"})
    assert resp.status_code == 200
    assert resp.json()["executed"] is False
    assert resp.json()["query"]
