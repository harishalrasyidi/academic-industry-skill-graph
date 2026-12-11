"""Pluggable intent classifier + rule-based implementation.

Rule-based scoring combines:
- paraphrase similarity (token_set_ratio against catalog paraphrases) — dominant signal
- bilingual facet keyword hits with longest-phrase-first span consumption
- extracted-entity relevance bonus / unmatched penalty

Confidence is the top score; if the margin over the runner-up is too small, or
the score is below the threshold, the result is a list of suggestions instead of
a guess. Threshold and margin are configurable via catalog/vocab.yaml.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import yaml
from rapidfuzz import fuzz, process

from app.services.catalog_loader import CQCatalog, CompetencyQuestion, load_catalog
from app.services.entity_extractor import ExtractedEntity, get_entity_extractor

_ENTITY_TO_TYPE = {
    "plo_label": "ProgramLearningOutcome",
    "peo_label": "ProgramEducationalObjective",
    "clo_label": "CourseLearningOutcome",
    "subplo_label": "SubProgramLearningOutcome",
}

# Concept tokens for structural gating: mapping CQs require both sides present.
_CONCEPT_TOKENS = {
    "peo": ("peo", "program educational objective", "tujuan pendidikan"),
    "plo": ("plo", "program learning outcome", "capaian pembelajaran lulusan"),
    "clo": ("clo", "cpmk", "course learning outcome", "capaian pembelajaran mata kuliah"),
    "course": ("mata kuliah", "matkul", "course"),
    "domain": ("domain", "kognitif", "afektif", "psikomotor", "cognitive", "affective", "psychomotor"),
    "clo_component": ("condition", "action", "criteria", "content", "komponen", "component"),
}
_REQUIRED_CONCEPTS = {
    "CQ_07": {"plo", "domain"},
    "CQ_08": {"peo", "plo"},
    "CQ_09": {"plo", "course"},
    "CQ_11": {"clo", "clo_component"},
    "CQ_12": {"clo", "domain"},
    "CQ_14": {"plo", "clo"},
}


@dataclass
class ClassificationResult:
    cq_id: str | None
    confidence: float
    matched_facets: list[str] = field(default_factory=list)
    matched_entities: list[ExtractedEntity] = field(default_factory=list)
    suggestions: list[tuple[str, float]] = field(default_factory=list)


class IntentClassifier(ABC):
    @abstractmethod
    def classify(self, text: str, entities: list[ExtractedEntity]) -> ClassificationResult: ...

    @abstractmethod
    def get_supported_cqs(self) -> list[str]: ...


class RuleBasedClassifier(IntentClassifier):
    def __init__(self, catalog: CQCatalog, vocab_path: str = "app/catalog/vocab.yaml") -> None:
        self.catalog = catalog
        self.vocab = self._load_vocab(vocab_path)
        self.config = self.vocab.get("classifier_config", {})
        self.inactive_intents = self.vocab.get("inactive_intents", {})
        self.oos_tokens = [t.lower() for t in self.vocab.get("out_of_scope_tokens", [])]
        self.entity_extractor = get_entity_extractor()
        self._facet_phrases = self._build_facet_phrases()

    def _load_vocab(self, path: str) -> dict:
        from pathlib import Path
        p = Path(path)
        if not p.is_absolute():
            p = Path(__file__).parent.parent.parent / p
        with open(p, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)

    def _build_facet_phrases(self) -> list[tuple[str, str, list[str]]]:
        """Flatten facet keywords into (phrase_lower, facet, cq_ids), longest first."""
        entries: list[tuple[str, str, list[str]]] = []
        for key in ("facet_keywords_id", "facet_keywords_en"):
            for e in self.vocab.get(key, []):
                entries.append((e["phrase"].lower(), e["facet"], list(e["cq_ids"])))
        entries.sort(key=lambda x: len(x[0]), reverse=True)
        return entries

    def get_supported_cqs(self) -> list[str]:
        return [cq.cq_id for cq in self.catalog.get_active_cqs()]

    def _match_facets(self, text_lower: str) -> dict[str, set[str]]:
        """Return {cq_id: {facet,...}} with longest-phrase-first span consumption."""
        consumed: list[tuple[int, int]] = []
        per_cq: dict[str, set[str]] = {}

        def overlaps(start: int, end: int) -> bool:
            return any(start < c_end and end > c_start for c_start, c_end in consumed)

        for phrase, facet, cq_ids in self._facet_phrases:
            start = text_lower.find(phrase)
            while start != -1:
                end = start + len(phrase)
                if not overlaps(start, end):
                    consumed.append((start, end))
                    for cid in cq_ids:
                        per_cq.setdefault(cid, set()).add(facet)
                start = text_lower.find(phrase, end)
        return per_cq

    def _paraphrase_score(self, text: str, cq: CompetencyQuestion) -> float:
        paras = cq.get_all_paraphrases()
        if not paras:
            return 0.0
        best = process.extractOne(text, paras, scorer=fuzz.token_set_ratio)
        return (best[1] / 100.0) if best else 0.0

    def _entity_relevant(self, entity: ExtractedEntity, cq: CompetencyQuestion) -> bool:
        if entity.entity_type == "gazetteer":
            return True
        wanted = _ENTITY_TO_TYPE.get(entity.entity_type)
        if not wanted:
            return False
        return any(
            col.filterable and col.filter_entity_type == wanted
            for col in cq.get_filterable_columns()
        )

    def rank(
        self,
        text: str,
        entities: list[ExtractedEntity],
        _facets: dict[str, set[str]] | None = None,
    ) -> list[tuple[str, float]]:
        """Return all active CQ scores sorted descending (for evaluation)."""
        text_lower = text.lower()
        facets = _facets if _facets is not None else self._match_facets(text_lower)

        para_w = float(self.config.get("paraphrase_weight", 1.0))
        facet_unit = float(self.config.get("facet_unit", 0.15))
        entity_unit = float(self.config.get("entity_unit", 0.15))
        penalty = float(self.config.get("unmatched_entity_penalty", 0.1))
        gate_penalty = float(self.config.get("concept_gate_penalty", 0.3))
        label_entities = [e for e in entities if e.entity_type != "gazetteer"]

        present = {
            concept
            for concept, tokens in _CONCEPT_TOKENS.items()
            if any(tok in text_lower for tok in tokens)
        }

        scores: dict[str, float] = {}
        for cq in self.catalog.get_active_cqs():
            para = self._paraphrase_score(text, cq) * para_w
            facet_score = min(1.0, len(facets.get(cq.cq_id, set())) * facet_unit)

            relevant = [e for e in entities if self._entity_relevant(e, cq)]
            entity_score = min(0.3, len(relevant) * entity_unit)

            score = para + facet_score + entity_score
            # Penalize label entities that cannot apply to this CQ.
            if label_entities and not relevant:
                score -= penalty
            # Mapping CQs need both concepts; penalize when one side is absent.
            required = _REQUIRED_CONCEPTS.get(cq.cq_id)
            if required and not required.issubset(present):
                score -= gate_penalty

            scores[cq.cq_id] = score

        return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)

    def classify(self, text: str, entities: list[ExtractedEntity]) -> ClassificationResult:
        text_lower = text.lower()

        # Reject queries targeting an intent whose ontology is not ready yet
        # or containing explicit out-of-scope domain tokens.
        for cq_id, spec in self.inactive_intents.items():
            if any(tok.lower() in text_lower for tok in spec.get("tokens", [])):
                return ClassificationResult(None, 0.0, [], entities, [])
        if any(tok in text_lower for tok in self.oos_tokens):
            return ClassificationResult(None, 0.0, [], entities, [])

        facets = self._match_facets(text_lower)

        ranked = self.rank(text, entities, _facets=facets)
        if not ranked:
            return ClassificationResult(None, 0.0, [], entities, [])

        matched_facets = {cid: sorted(facets.get(cid, set())) for cid, _ in ranked}
        top_id, top_raw = ranked[0]
        confidence = max(0.0, min(1.0, top_raw))

        min_score = float(self.config.get("min_score", 0.5))
        margin_thr = float(self.config.get("margin_threshold", 0.06))
        second_raw = ranked[1][1] if len(ranked) > 1 else 0.0

        low_confidence = confidence < min_score or (top_raw - second_raw) < margin_thr
        if low_confidence:
            suggestions = [
                (cid, max(0.0, min(1.0, raw))) for cid, raw in ranked[:3]
            ]
            return ClassificationResult(
                cq_id=None,
                confidence=confidence,
                matched_facets=matched_facets.get(top_id, []),
                matched_entities=entities,
                suggestions=suggestions,
            )

        return ClassificationResult(
            cq_id=top_id,
            confidence=confidence,
            matched_facets=matched_facets.get(top_id, []),
            matched_entities=entities,
            suggestions=[],
        )


_classifier: IntentClassifier | None = None


def get_classifier(catalog: CQCatalog | None = None) -> IntentClassifier:
    global _classifier
    if _classifier is None:
        _classifier = RuleBasedClassifier(catalog or load_catalog())
    return _classifier


def set_classifier(classifier: IntentClassifier) -> None:
    global _classifier
    _classifier = classifier