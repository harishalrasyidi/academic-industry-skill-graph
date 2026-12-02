"""Run all active CQ SPARQL queries against Fuseki. Oracle for Phase 2."""
import asyncio
import json
import sys
import time

import httpx

sys.path.insert(0, ".")
from app.services.catalog_loader import load_catalog

FUSEKI_URL = "http://localhost:3030/myDataset/query"


async def run(query: str) -> dict:
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            FUSEKI_URL,
            content=query,
            headers={"Content-Type": "application/sparql-query", "Accept": "application/sparql-results+json"},
        )
    return {"status": resp.status_code, "body": resp.text}


async def main():
    catalog = load_catalog()
    results = {}
    for cq in catalog.get_active_cqs():
        sparql = cq.get_active_sparql()
        t0 = time.time()
        try:
            r = await run(sparql)
            elapsed = time.time() - t0
            if r["status"] == 200:
                data = json.loads(r["body"])
                rows = data.get("results", {}).get("bindings", [])
                vars_ = data.get("head", {}).get("vars", [])
                results[cq.cq_id] = {"ok": True, "rows": len(rows), "vars": vars_, "ms": round(elapsed * 1000)}
                print(f"{cq.cq_id}: OK  rows={len(rows):4d} vars={vars_}")
            else:
                results[cq.cq_id] = {"ok": False, "status": r["status"], "error": r["body"][:300]}
                print(f"{cq.cq_id}: FAIL status={r['status']} {r['body'][:200]}")
        except Exception as e:
            results[cq.cq_id] = {"ok": False, "error": str(e)}
            print(f"{cq.cq_id}: EXC {e}")

    with open("fuseki_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print("\nSaved fuseki_results.json")


if __name__ == "__main__":
    asyncio.run(main())