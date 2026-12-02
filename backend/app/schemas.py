from pydantic import BaseModel, Field


class SparqlQueryRequest(BaseModel):
    query: str = Field(min_length=1)


class AskRequest(BaseModel):
    query: str = Field(default="", )
    output: str = Field(default="sparql")  # "sparql" | "cypher"
    cq_id: str | None = None  # explicit CQ selection (from suggestion chips)
    filters: dict[str, str] = Field(default_factory=dict)
    limit: int = Field(default=200, ge=1, le=1000)


class AskResponse(BaseModel):
    cq_id: str | None = None
    canonical_question: str | None = None
    sparql: str | None = None
    cypher: str | None = None
    query: str | None = None  # selected output
    columns: list[str] = Field(default_factory=list)
    rows: list[dict] = Field(default_factory=list)
    executed: bool = False
    top3: list[str] = Field(default_factory=list)
    message: str = ""
