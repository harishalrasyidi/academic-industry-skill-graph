from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import logging

logger = logging.getLogger(__name__)

from .fuseki import FusekiError, execute_select, execute_sparql, sparql_iri
from .config import CORS_ALLOW_ORIGINS
from .schemas import SparqlQueryRequest, AskRequest, AskResponse

@asynccontextmanager
async def _lifespan(_app: FastAPI):
    try:
        await _extractor.gazetteer.load_from_fuseki()
    except Exception as exc:
        logger.info("Gazetteer preload skipped: %s", exc)
    try:
        yield
    finally:
        close_driver()


app = FastAPI(title="LOD Explorer SPARQL API", version="1.0.0", lifespan=_lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(CORS_ALLOW_ORIGINS),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/")
async def read_root():
    return {"service": "LOD Explorer", "status": "ok"}


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.post("/api/query")
async def query_sparql(request: SparqlQueryRequest):
    try:
        return await execute_sparql(request.query)
    except FusekiError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


async def resource_details(uri: str):
    subject = sparql_iri(uri)
    rows = await execute_select(f"""
        SELECT ?predicate ?object ?objectType
        WHERE {{
            {subject} ?predicate ?object .
            BIND(IF(isIRI(?object), "iri", IF(isBlank(?object), "blank", "literal")) AS ?objectType)
        }}
        ORDER BY ?predicate
    """)
    return {"uri": uri, "properties": rows}


@app.get("/api/resources")
async def get_resource(uri: str):
    try:
        return await resource_details(uri)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FusekiError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/properties")
async def get_property(uri: str):
    try:
        property_iri = sparql_iri(uri)
        rows = await execute_select(f"""
            SELECT ?type ?domain ?range
            WHERE {{
                {property_iri} a ?type .
                OPTIONAL {{ {property_iri} <http://www.w3.org/2000/01/rdf-schema#domain> ?domain }}
                OPTIONAL {{ {property_iri} <http://www.w3.org/2000/01/rdf-schema#range> ?range }}
            }}
        """)
        examples = await execute_select(f"""
            SELECT ?subject ?value
            WHERE {{ ?subject {property_iri} ?value }}
            LIMIT 30
        """)
        return {"uri": uri, "metadata": rows, "examples": examples}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FusekiError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/term-info")
async def get_term_info(uri: str):
    try:
        term = sparql_iri(uri)
        rows = await execute_select(f"""
            PREFIX owl: <http://www.w3.org/2002/07/owl#>
            SELECT ?type
            WHERE {{
                {term} a ?type .
                FILTER(?type IN (owl:ObjectProperty, owl:DatatypeProperty, owl:Class))
            }}
        """)
        types = {row["type"]["value"] for row in rows if row.get("type")}
        property_types = {
            "http://www.w3.org/2002/07/owl#ObjectProperty",
            "http://www.w3.org/2002/07/owl#DatatypeProperty",
        }
        kind = "property" if types & property_types else "entity"
        return {"uri": uri, "kind": kind, "types": sorted(types)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FusekiError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


from .services.catalog_loader import load_catalog
from .services.entity_extractor import get_entity_extractor
from .services.intent_classifier import get_classifier
from .services.cypher_executor import CypherError, close_driver, execute_cypher
from .services.result_filter import apply_filters

_catalog = load_catalog()
_extractor = get_entity_extractor()
_classifier = get_classifier(_catalog)


def _sparql_rows(payload: dict) -> tuple[list[dict], list[str]]:
    columns = payload.get("head", {}).get("vars", [])
    bindings = payload.get("results", {}).get("bindings", [])
    rows = [
        {col: binding[col].get("value") for col in columns if col in binding}
        for binding in bindings
    ]
    return rows, columns


@app.get("/api/cq")
async def list_cqs():
    return [
        {
            "cq_id": cq.cq_id,
            "canonical_question": cq.canonical_question,
            "status": cq.status,
        }
        for cq in _catalog.competency_questions
    ]


@app.get("/api/cq/{cq_id}")
async def get_cq(cq_id: str):
    cq = _catalog.get_cq(cq_id)
    if cq is None:
        raise HTTPException(status_code=404, detail=f"CQ {cq_id} tidak ditemukan.")
    return {
        "cq_id": cq.cq_id,
        "canonical_question": cq.canonical_question,
        "status": cq.status,
        "sparql": cq.get_active_sparql(),
        "cypher": cq.get_active_cypher(),
        "result_columns": [c.model_dump() for c in cq.get_active_result_columns()],
    }


async def _try_execute(cq, want_cypher: bool, statement: str):
    """Best-effort execution: return (rows, columns, executed, reason).

    Execution is a bonus on top of handing the user the query. Any failure
    (DB not configured, unreachable, or rejecting the query) degrades to
    query-only output instead of an error. `reason` is only for server logs;
    it is never shown to the end user.
    """
    try:
        if want_cypher:
            rows = execute_cypher(statement)
            columns = list(rows[0].keys()) if rows else [c.name for c in cq.get_active_result_columns()]
        else:
            payload = await execute_sparql(statement)
            rows, columns = _sparql_rows(payload)
        return rows, columns, True, ""
    except (CypherError, FusekiError) as exc:
        logger.info("CQ execution skipped (%s): %s", "cypher" if want_cypher else "sparql", exc)
        return [], [c.name for c in cq.get_active_result_columns()], False, str(exc)
    except Exception as exc:  # never let an optional executor break the response
        logger.warning("Unexpected CQ execution error: %s", exc)
        return [], [c.name for c in cq.get_active_result_columns()], False, str(exc)


_ENTITY_FILTER_TYPE = {
    "plo_label": "ProgramLearningOutcome",
    "peo_label": "ProgramEducationalObjective",
    "clo_label": "CourseLearningOutcome",
    "subplo_label": "SubProgramLearningOutcome",
}


def _entities_to_filters(cq, entities) -> dict[str, str]:
    """Map extracted label entities to matching filterable CQ columns."""
    if not entities:
        return {}
    by_type = {
        col.filter_entity_type: col.name
        for col in cq.get_active_result_columns()
        if col.filterable and col.filter_entity_type
    }
    auto: dict[str, str] = {}
    for ent in entities:
        wanted = _ENTITY_FILTER_TYPE.get(ent.entity_type)
        col_name = by_type.get(wanted) if wanted else None
        if col_name and col_name not in auto:
            auto[col_name] = ent.canonical
    return auto


@app.post("/api/ask")
async def ask(request: AskRequest):
    # An explicit cq_id (from a suggestion chip / CQ picker) bypasses classification.
    selected = (request.cq_id or "").strip().upper() or None
    entities = []
    if selected:
        cq = _catalog.get_cq(selected)
        if cq is None or not cq.is_active():
            return AskResponse(
                cq_id=None,
                top3=[],
                message=f"{selected} tidak tersedia.",
            )
        result_cq_id = selected
    else:
        if not request.query.strip():
            return AskResponse(
                cq_id=None,
                top3=[],
                message="Tulis pertanyaan dulu.",
            )
        entities = _extractor.extract(request.query)
        result = _classifier.classify(request.query, entities)

        if not result.cq_id:
            top3_ids = [cid for cid, _ in result.suggestions][:3]
            return AskResponse(
                cq_id=None,
                top3=top3_ids,
                message="",
            )
        result_cq_id = result.cq_id

    cq = _catalog.get_cq(result_cq_id)
    if cq is None:
        return AskResponse(cq_id=result_cq_id, top3=[], message="CQ tidak ada di catalog.")

    want_cypher = request.output.lower() == "cypher"
    statement = cq.get_active_cypher() if want_cypher else cq.get_active_sparql()

    if not statement:
        return AskResponse(
            cq_id=result_cq_id,
            top3=[],
            message=f"CQ {result_cq_id} tidak punya {request.output}.",
        )

    rows, columns, executed, _reason = await _try_execute(cq, want_cypher, statement)

    filtered = rows
    extras = []
    if executed:
        merged_filters = {**_entities_to_filters(cq, entities), **request.filters}
        filtered, applied, ignored = apply_filters(cq, rows, merged_filters)
        if applied:
            extras.append(f"filter: {applied}")
        if ignored:
            extras.append(f"diabaikan: {ignored}")

    if executed:
        message = f"OK, {len(filtered)} dari {len(rows)} baris."
    else:
        message = "Query siap dipakai. Salin query di bawah untuk menjalankannya."
    if extras:
        message += " " + "; ".join(extras)

    return AskResponse(
        cq_id=result_cq_id,
        canonical_question=cq.canonical_question,
        sparql=cq.get_active_sparql(),
        cypher=cq.get_active_cypher(),
        query=statement,
        columns=columns,
        rows=filtered[: request.limit],
        executed=executed,
        top3=[],
        message=message,
    )