"""End-to-end check: NL sentence -> CQ -> run SPARQL (Fuseki) and Cypher (Neo4j)
-> compare the two result sets after normalization.

Usage (from backend/):
    $env:FUSEKI_QUERY_URL='http://localhost:3030/myDataset/query'
    $env:NEO4J_PASSWORD='...'
    python ../scripts/check_nl_equivalence.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.config import FUSEKI_QUERY_URL, FUSEKI_TIMEOUT_SECONDS
from app.services import cypher_executor
from app.services.catalog_loader import load_catalog
from app.services.entity_extractor import EntityExtractor
from app.services.intent_classifier import RuleBasedClassifier
from app.services.result_normalizer import (
    column_names_from_sparql,
    normalize_cypher,
    normalize_sparql,
)

SENTENCES = [
    "apa nama prodi beserta visi misi",
    "daftar kurikulum yang dimiliki program studi",
    "PEO program studi apa saja?",
    "capaian pembelajaran lulusan prodi",
    "referensi kurikulum dan badan akreditasi",
    "mapping KKNI di PEO",
    "domain PLO kognitif afektif",
    "mapping PEO ke PLO",
    "PLO dan matkul mappingnya gimana?",
    "CPMK dalam kurikulum",
    "komponen CLO condition action content criteria",
    "domain CPMK",
    "kategori pengetahuan CLO",
    "alignment PLO CLO",
]


def run_sparql(query: str) -> dict:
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


def main() -> int:
    catalog = load_catalog()
    extractor = EntityExtractor()
    classifier = RuleBasedClassifier(catalog)

    mismatches = 0
    rows_out = []

    for sentence in SENTENCES:
        entities = extractor.extract(sentence)
        result = classifier.classify(sentence, entities)
        cq_id = result.cq_id

        if not cq_id:
            rows_out.append(
                {
                    "sentence": sentence,
                    "cq_id": None,
                    "status": "NO_MATCH",
                    "suggestions": [cid for cid, _ in result.suggestions],
                }
            )
            mismatches += 1
            continue

        cq = catalog.get_cq(cq_id)
        sparql = cq.get_active_sparql()
        cypher = cq.get_active_cypher()

        t0 = time.time()
        payload = run_sparql(sparql)
        sparql_ms = round((time.time() - t0) * 1000)

        columns = column_names_from_sparql(payload)
        sparql_rows = normalize_sparql(payload.get("results", {}).get("bindings", []), columns)

        t0 = time.time()
        cypher_records = cypher_executor.execute_cypher(cypher)
        cypher_ms = round((time.time() - t0) * 1000)
        cypher_rows = normalize_cypher(cypher_records, columns)

        only_sparql = sparql_rows - cypher_rows
        only_cypher = cypher_rows - sparql_rows
        equal = not only_sparql and not only_cypher
        if not equal:
            mismatches += 1

        rows_out.append(
            {
                "sentence": sentence,
                "cq_id": cq_id,
                "confidence": round(result.confidence, 3),
                "status": "EQUAL" if equal else "DIFF",
                "sparql_rows": len(sparql_rows),
                "cypher_rows": len(cypher_rows),
                "only_sparql": len(only_sparql),
                "only_cypher": len(only_cypher),
                "sparql_ms": sparql_ms,
                "cypher_ms": cypher_ms,
                "columns": columns,
                "sample_only_sparql": [list(r) for r in list(only_sparql)[:2]],
                "sample_only_cypher": [list(r) for r in list(only_cypher)[:2]],
            }
        )

    print(f"{'CQ':7} {'STATUS':6} {'SPARQL':>7} {'CYPHER':>7} {'DIFF':>5}  SENTENCE")
    print("-" * 100)
    for row in rows_out:
        if row["status"] == "NO_MATCH":
            print(f"{'-':7} {'NO_MATCH':8} {'-':>7} {'-':>7} {'-':>5}  {row['sentence']}")
            continue
        diff = row["only_sparql"] + row["only_cypher"]
        print(
            f"{row['cq_id']:7} {row['status']:6} {row['sparql_rows']:7d} "
            f"{row['cypher_rows']:7d} {diff:5d}  {row['sentence']}"
        )

    out_path = Path(__file__).resolve().parent.parent / "nl_equivalence_report.json"
    out_path.write_text(json.dumps(rows_out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n{'ALL EQUAL' if mismatches == 0 else f'{mismatches} MISMATCH(ES)'}")
    print(f"report: {out_path}")
    return 0 if mismatches == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())