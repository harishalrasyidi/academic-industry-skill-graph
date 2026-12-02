import os


FUSEKI_QUERY_URL = os.getenv("FUSEKI_QUERY_URL", "http://localhost:3030/myDataset/query")
FUSEKI_TIMEOUT_SECONDS = float(os.getenv("FUSEKI_TIMEOUT_SECONDS", "15"))
CORS_ALLOW_ORIGINS = tuple(
	origin.strip()
	for origin in os.getenv("CORS_ALLOW_ORIGINS", "").split(",")
	if origin.strip()
)

# Neo4j (n10s import: SHORTEN, ARRAY, LABELS; prefix OBC)
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE", "neo4j")
NEO4J_TIMEOUT_SECONDS = float(os.getenv("NEO4J_TIMEOUT_SECONDS", "30"))