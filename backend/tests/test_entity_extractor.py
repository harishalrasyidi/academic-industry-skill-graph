"""Tests for entity extraction: label variants + normalization + no false positives."""
import pytest

from app.services.entity_extractor import EntityExtractor, normalize_label


@pytest.fixture(scope="module")
def extractor() -> EntityExtractor:
    return EntityExtractor()


@pytest.mark.parametrize("text,expected", [
    ("tampilkan PLO 1.1", ("plo_label", "PLO_1_1")),
    ("plo_1_1 dan plo-2-1", ("plo_label", "PLO_1_1")),
    ("PEO B", ("peo_label", "PEO_B")),
    ("PEO_B1", ("peo_label", "PEO_B1")),
    ("clo 10", ("clo_label", "CLO_10")),
    ("Sub PLO 1.1.1", ("subplo_label", "SUBPLO_1_1_1")),
])
def test_label_variants(extractor, text, expected):
    found = {(e.entity_type, e.canonical) for e in extractor.extract(text)}
    assert expected in found


def test_multiple_labels(extractor):
    ents = extractor.extract("tampilkan PLO 1.1 dan PEO B")
    canon = {e.canonical for e in ents}
    assert canon == {"PLO_1_1", "PEO_B"}


def test_no_false_positive_on_words(extractor):
    # "PEO program", "PLO kognitif", "CLO domain" must not yield labels
    ents = extractor.extract("domain PLO kognitif dan CLO domain, PEO program")
    assert ents == []


def test_normalize_label_function():
    assert normalize_label("plo", "1.1") == ("plo_label", "PLO_1_1")
    assert normalize_label("Sub PLO", "1.1.1") == ("subplo_label", "SUBPLO_1_1_1")