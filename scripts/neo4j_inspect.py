"""Inspect Neo4j schema: labels, relationship types, property keys, list-valued props."""
import os
import sys

sys.path.insert(0, ".")
from app.config import NEO4J_DATABASE, NEO4J_PASSWORD, NEO4J_URI, NEO4J_USER
from neo4j import GraphDatabase

if not NEO4J_PASSWORD:
    print("Set NEO4J_PASSWORD env var first.")
    sys.exit(1)

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
with driver.session(database=NEO4J_DATABASE) as s:
    print("== Labels ==")
    for r in s.run("CALL db.labels() YIELD label RETURN label ORDER BY label"):
        print(" ", r["label"])
    print("== Relationship types ==")
    for r in s.run("CALL db.relationshipTypes() YIELD relationshipType RETURN relationshipType ORDER BY relationshipType"):
        print(" ", r["relationshipType"])
    print("== Property keys ==")
    for r in s.run("CALL db.propertyKeys() YIELD propertyKey RETURN propertyKey ORDER BY propertyKey"):
        print(" ", r["propertyKey"])
    print("== List-valued properties (sample) ==")
    q = (
        "MATCH (n) UNWIND keys(n) AS k "
        "WITH k, n[k] AS v WHERE v IS NOT NULL AND (v IS :: LIST<ANY>) "
        "RETURN k, count(*) AS c LIMIT 50"
    )
    try:
        found = False
        for r in s.run(q):
            found = True
            print(" ", r["k"], "count=", r["c"])
        if not found:
            print("  none")
    except Exception as e:
        print("  list-check unsupported:", str(e)[:120])

    print("== Value shapes (sample) ==")
    vq = (
        "MATCH (n) WHERE n.OBC__programName IS NOT NULL OR n.OBC__courseName IS NOT NULL "
        "OR n.OBC__label IS NOT NULL "
        "RETURN labels(n)[0] AS l, n.OBC__programName AS pn, n.OBC__courseName AS cn, "
        "n.OBC__label AS lb, n.OBC__description AS de, n.OBC__description_eng AS den, n.OBC__action AS ac "
        "LIMIT 15"
    )
    for r in s.run(vq):
        parts = []
        for k in ("pn", "cn", "lb", "de", "den", "ac"):
            v = r[k]
            if v is None:
                continue
            parts.append(f"{k}={type(v).__name__}:{v!r}")
        print(" ", r["l"], "|", " ".join(parts))

    print("== uri shape ==")
    for r in s.run("MATCH (n) WHERE n.uri IS NOT NULL RETURN n.uri AS u LIMIT 3"):
        u = r["u"]
        print("  pytype=", type(u).__name__, "value=", repr(u))
driver.close()