"""Tests for the rule-based intent classifier (sanity, not full eval)."""
import pytest

from app.services.catalog_loader import load_catalog
from app.services.entity_extractor import EntityExtractor
from app.services.intent_classifier import RuleBasedClassifier


@pytest.fixture(scope="module")
def clf() -> RuleBasedClassifier:
    return RuleBasedClassifier(load_catalog())


@pytest.fixture(scope="module")
def extractor() -> EntityExtractor:
    return EntityExtractor()


@pytest.mark.parametrize("text,expected", [
    ("apa nama prodi beserta visi misi", "CQ_01"),
    ("daftar kurikulum yang dimiliki program studi", "CQ_02"),
    ("PEO program studi apa saja?", "CQ_03"),
    ("capaian pembelajaran lulusan prodi", "CQ_04"),
    ("referensi kurikulum dan badan akreditasi", "CQ_05"),
    ("mapping KKNI di PEO", "CQ_06"),
    ("domain PLO kognitif afektif", "CQ_07"),
    ("mapping PEO ke PLO", "CQ_08"),
    ("PLO dan matkul mappingnya gimana?", "CQ_09"),
    ("CPMK dalam kurikulum", "CQ_10"),
    ("komponen CLO condition action content criteria", "CQ_11"),
    ("domain CPMK", "CQ_12"),
    ("kategori pengetahuan CLO", "CQ_13"),
    ("alignment PLO CLO", "CQ_14"),
])
def test_classification(clf, extractor, text, expected):
    ents = extractor.extract(text)
    result = clf.classify(text, ents)
    assert result.cq_id == expected, (
        f"expected {expected}, got {result.cq_id} "
        f"(conf={result.confidence:.2f}, sugg={result.suggestions})"
    )


def test_label_entities_used(clf, extractor):
    text = "tampilkan PLO 1.1 dan PEO B"
    ents = extractor.extract(text)
    result = clf.classify(text, ents)
    assert result.cq_id == "CQ_08"
    assert {e.canonical for e in result.matched_entities} >= {"PLO_1_1", "PEO_B"}


def test_low_confidence_returns_suggestions(clf, extractor):
    text = "qwerty zxcv asdf"
    ents = extractor.extract(text)
    result = clf.classify(text, ents)
    assert result.cq_id is None
    assert result.suggestions  # non-empty
    assert all(0.0 <= score <= 1.0 for _, score in result.suggestions)