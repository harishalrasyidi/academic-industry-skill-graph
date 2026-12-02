"""Entity extraction for NL query: regex label normalization + gazetteer fuzzy match.

Label variants accepted: "PLO 1.1", "plo_1_1", "PLO-1-1", "PLO_B1", "CLO 10",
"Sub PLO 1.1.1". Normalized to canonical labels present in the OBC data
(e.g. PLO_1_1, PEO_B, CLO_10, SUBPLO_1_1_1).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import httpx
from rapidfuzz import fuzz, process

from app.config import FUSEKI_QUERY_URL, FUSEKI_TIMEOUT_SECONDS


@dataclass(frozen=True)
class ExtractedEntity:
    entity_type: str   # plo_label | peo_label | clo_label | subplo_label | gazetteer
    canonical: str     # normalized label / matched gazetteer entry
    matched_text: str  # original substring
    confidence: float  # 0..1
    source: str        # "regex" | "gazetteer"


# Prefix -> canonical prefix. Matches "PLO", "Sub PLO", "sub-plo", etc.
# Rest: letter label ("B", "B1") or numeric label ("1", "1.1", "1_1"), not
# followed by another letter (so "PEO program" does not match "PEO_P").
_LABEL_RE = re.compile(
    r"(?i)\b(sub[\s_.-]*plo|plo|peo|clo)[\s_.-]*"
    r"([a-z]\d*|\d+(?:[\s_.-]+\d+)*)(?![a-z])"
)
_PREFIX_CANON = {"plo": "PLO", "peo": "PEO", "clo": "CLO", "subplo": "SUBPLO"}
_ENTITY_TYPE = {"PLO": "plo_label", "PEO": "peo_label", "CLO": "clo_label", "SUBPLO": "subplo_label"}


def normalize_label(prefix: str, rest: str) -> tuple[str, str]:
    """Return (entity_type, canonical_label)."""
    canon_prefix = _PREFIX_CANON[re.sub(r"[\s_.-]+", "", prefix.lower())]
    body = re.sub(r"[\s_.-]+", "_", rest.strip()).upper()
    return _ENTITY_TYPE[canon_prefix], f"{canon_prefix}_{body}"


class Gazetteer:
    """Entity names loaded from Fuseki and cached in memory."""

    FIELDS = {
        "study_programs": "SELECT DISTINCT ?name WHERE { ?sp a obc:StudyProgram ; obc:programName ?name }",
        "curricula": "SELECT DISTINCT ?name WHERE { ?c a obc:Curriculum ; obc:curriculumName ?name }",
        "courses": "SELECT DISTINCT ?name WHERE { ?c a obc:Course ; obc:courseName ?name }",
        "subject_matters": "SELECT DISTINCT ?label WHERE { ?sm a obc:SubjectMatter ; obc:label ?label }",
        "knowledge_categories": "SELECT DISTINCT ?label WHERE { ?kc a obc:KnowledgeCategory ; obc:label ?label }",
        "learning_domains": "SELECT DISTINCT ?label WHERE { ?ld a obc:LearningDomain ; obc:label ?label }",
    }
    PREFIXES = "PREFIX obc: <http://www.semanticweb.org/ami/ontologies/2024/0/OBC#> "

    def __init__(self) -> None:
        for field in self.FIELDS:
            setattr(self, field, [])
        self._loaded = False

    @property
    def loaded(self) -> bool:
        return self._loaded

    async def load_from_fuseki(self, url: str | None = None) -> None:
        """Populate gazetteer from Fuseki. No-op if URL missing or unreachable."""
        url = url or FUSEKI_QUERY_URL
        if not url:
            return
        async with httpx.AsyncClient(timeout=FUSEKI_TIMEOUT_SECONDS) as client:
            for field, query in self.FIELDS.items():
                try:
                    resp = await client.post(
                        url,
                        content=self.PREFIXES + query,
                        headers={
                            "Content-Type": "application/sparql-query",
                            "Accept": "application/sparql-results+json",
                        },
                    )
                    resp.raise_for_status()
                    bindings = resp.json().get("results", {}).get("bindings", [])
                    key = "name" if "?name" in query else "label"
                    setattr(self, field, sorted({b[key]["value"] for b in bindings if key in b}))
                except (httpx.HTTPError, ValueError, KeyError):
                    # Gazebo is optional; keep empty on failure.
                    setattr(self, field, [])
        self._loaded = True

    def fuzzy_match(self, text: str, field: str, threshold: int = 82) -> list[tuple[str, float]]:
        """Return (entry, score 0..1) for fuzzy matches against a gazetteer field."""
        source = getattr(self, field, [])
        if not source:
            return []
        results = process.extract(text, source, scorer=fuzz.token_set_ratio, limit=5)
        return [(entry, score / 100.0) for entry, score, _ in results if score >= threshold]


class EntityExtractor:
    def __init__(self, gazetteer: Gazetteer | None = None) -> None:
        self.gazetteer = gazetteer or Gazetteer()

    def extract(self, text: str) -> list[ExtractedEntity]:
        entities: list[ExtractedEntity] = []

        # 1. Structured labels (PLO/PEO/CLO/SubPLO) via regex
        for match in _LABEL_RE.finditer(text):
            entity_type, canonical = normalize_label(match.group(1), match.group(2))
            entities.append(ExtractedEntity(
                entity_type=entity_type,
                canonical=canonical,
                matched_text=match.group(0),
                confidence=1.0,
                source="regex",
            ))

        # 2. Gazetteer fuzzy match for named entities (program/course/etc.)
        if self.gazetteer.loaded:
            for field in ("study_programs", "curricula", "courses"):
                for entry, score in self.gazetteer.fuzzy_match(text, field):
                    entities.append(ExtractedEntity(
                        entity_type="gazetteer",
                        canonical=entry,
                        matched_text=entry,
                        confidence=score,
                        source="gazetteer",
                    ))

        # Deduplicate by (type, canonical), keeping highest confidence
        best: dict[tuple[str, str], ExtractedEntity] = {}
        for e in entities:
            key = (e.entity_type, e.canonical)
            if key not in best or e.confidence > best[key].confidence:
                best[key] = e
        return list(best.values())


_extractor: EntityExtractor | None = None


def get_entity_extractor() -> EntityExtractor:
    global _extractor
    if _extractor is None:
        _extractor = EntityExtractor()
    return _extractor