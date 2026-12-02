"""CQ Catalog loader with Pydantic models and SHA-256 validation."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator


class ResultColumn(BaseModel):
    name: str
    type: Literal["string", "uri", "dateTime", "integer", "decimal", "boolean"]
    filterable: bool = False
    filter_entity_type: str | None = None


class SPARQLVariant(BaseModel):
    variant_id: str
    status: Literal["active", "inactive"]
    reason: str | None = None
    sparql_verbatim: str
    sparql_sha256: str
    cypher: str = ""
    result_columns: list[ResultColumn] = Field(default_factory=list)

    @field_validator("sparql_sha256")
    @classmethod
    def validate_sha256(cls, v: str, info) -> str:
        # The actual SPARQL is in sparql_verbatim
        # We'll validate at model level after all fields are set
        return v

    def verify_sha256(self) -> bool:
        """Verify that sparql_sha256 matches the verbatim SPARQL."""
        computed = hashlib.sha256(self.sparql_verbatim.encode("utf-8")).hexdigest()
        return computed == self.sparql_sha256


class CompetencyQuestion(BaseModel):
    cq_id: str
    canonical_question: str
    principle: str = ""
    status: Literal["active", "inactive"] = "active"
    notes: str | None = None
    reason: str | None = None  # for inactive CQs
    sparql_verbatim: str = ""
    sparql_sha256: str = ""
    cypher: str = ""
    result_columns: list[ResultColumn] = Field(default_factory=list)
    variants: list[SPARQLVariant] | None = None
    paraphrases_id: list[str] = Field(default_factory=list)
    paraphrases_en: list[str] = Field(default_factory=list)
    paraphrases_mixed: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def verify_sha256(self) -> "CompetencyQuestion":
        # For CQ_04 with variants, verify active variant
        if self.variants:
            for v in self.variants:
                if v.status == "active":
                    if not v.verify_sha256():
                        raise ValueError(f"SHA-256 mismatch for {self.cq_id} variant {v.variant_id}")
        # For CQs without variants, verify direct sparql
        elif self.sparql_verbatim:
            computed = hashlib.sha256(self.sparql_verbatim.encode("utf-8")).hexdigest()
            if computed != self.sparql_sha256:
                raise ValueError(f"SHA-256 mismatch for {self.cq_id}: expected {computed}, got {self.sparql_sha256}")
        return self

    def get_active_sparql(self) -> str:
        """Get the active SPARQL query text."""
        if self.variants:
            for v in self.variants:
                if v.status == "active":
                    return v.sparql_verbatim
        return self.sparql_verbatim

    def get_active_cypher(self) -> str:
        """Get the active Cypher query text."""
        if self.variants:
            for v in self.variants:
                if v.status == "active":
                    return v.cypher
        return self.cypher

    def get_active_result_columns(self) -> list[ResultColumn]:
        """Get the active result columns."""
        if self.variants:
            for v in self.variants:
                if v.status == "active":
                    return v.result_columns
        return self.result_columns

    def get_all_paraphrases(self) -> list[str]:
        """Get all paraphrases for classifier training."""
        return self.paraphrases_id + self.paraphrases_en + self.paraphrases_mixed

    def is_active(self) -> bool:
        return self.status == "active"

    def get_filterable_columns(self) -> list[ResultColumn]:
        """Get columns that can be filtered by user-provided params."""
        cols = self.get_active_result_columns()
        return [c for c in cols if c.filterable]


class CQCatalog(BaseModel):
    version: int
    namespace: str
    prefixes: dict[str, str]
    competency_questions: list[CompetencyQuestion]

    def get_cq(self, cq_id: str) -> CompetencyQuestion | None:
        for cq in self.competency_questions:
            if cq.cq_id == cq_id:
                return cq
        return None

    def get_active_cqs(self) -> list[CompetencyQuestion]:
        return [cq for cq in self.competency_questions if cq.is_active()]

    def get_inactive_cqs(self) -> list[CompetencyQuestion]:
        return [cq for cq in self.competency_questions if not cq.is_active()]


def load_catalog(path: str | Path = "app/catalog/cq_catalog.yaml") -> CQCatalog:
    """Load and validate the CQ catalog from YAML."""
    # Resolve path relative to this file's directory
    if isinstance(path, str):
        path = Path(path)
    if not path.is_absolute():
        path = Path(__file__).parent.parent.parent / path
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return CQCatalog(**data)


def verify_catalog_integrity(catalog: CQCatalog) -> list[str]:
    """Verify all SHA-256 hashes. Returns list of errors (empty if all OK)."""
    errors = []
    for cq in catalog.competency_questions:
        try:
            # Validation happens in model_validator
            cq.model_validate(cq.model_dump())
        except ValueError as e:
            errors.append(str(e))
    return errors