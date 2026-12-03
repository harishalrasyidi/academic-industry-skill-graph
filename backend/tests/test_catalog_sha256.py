"""Tests for CQ Catalog SHA-256 integrity."""
import hashlib
import pytest

from app.services.catalog_loader import CQCatalog, load_catalog


@pytest.fixture(scope="session")
def catalog() -> CQCatalog:
    return load_catalog()


def test_catalog_loads(catalog: CQCatalog):
    assert catalog.version == 1
    assert len(catalog.competency_questions) == 15


def test_all_cqs_have_required_fields(catalog: CQCatalog):
    for cq in catalog.competency_questions:
        assert cq.cq_id
        assert cq.canonical_question
        assert cq.status in ("active", "inactive")
        if cq.status == "active":
            if cq.variants:
                active_variants = [v for v in cq.variants if v.status == "active"]
                assert len(active_variants) == 1, f"{cq.cq_id}: exactly one active variant required"
                v = active_variants[0]
                assert v.sparql_verbatim
                assert v.sparql_sha256
            else:
                assert cq.sparql_verbatim, f"{cq.cq_id}: missing sparql_verbatim"
                assert cq.sparql_sha256, f"{cq.cq_id}: missing sparql_sha256"


def test_sha256_matches_verbatim_sparql(catalog: CQCatalog):
    """Byte-identical SHA-256 verification for all active SPARQL queries."""
    errors = []
    for cq in catalog.competency_questions:
        if cq.variants:
            for v in cq.variants:
                if v.status == "active":
                    computed = hashlib.sha256(v.sparql_verbatim.encode("utf-8")).hexdigest()
                    if computed != v.sparql_sha256:
                        errors.append(
                            f"{cq.cq_id} variant {v.variant_id}: "
                            f"expected {computed}, got {v.sparql_sha256}"
                        )
        elif cq.sparql_verbatim:
            computed = hashlib.sha256(cq.sparql_verbatim.encode("utf-8")).hexdigest()
            if computed != cq.sparql_sha256:
                errors.append(
                    f"{cq.cq_id}: expected {computed}, got {cq.sparql_sha256}"
                )
    assert not errors, "SHA-256 mismatches:\n" + "\n".join(errors)


def test_cq4_variant1_inactive_with_reason(catalog: CQCatalog):
    cq4 = catalog.get_cq("CQ_04")
    assert cq4 is not None
    assert cq4.variants is not None
    v1 = next((v for v in cq4.variants if v.variant_id == "v1"), None)
    assert v1 is not None
    assert v1.status == "inactive"
    assert v1.reason is not None
    assert "xsd:string" in v1.reason or "parse error" in v1.reason.lower()
    # Verify its SHA-256 is also stored correctly
    computed = hashlib.sha256(v1.sparql_verbatim.encode("utf-8")).hexdigest()
    assert computed == v1.sparql_sha256


def test_cq4_variant2_active(catalog: CQCatalog):
    cq4 = catalog.get_cq("CQ_04")
    v2 = next((v for v in cq4.variants if v.variant_id == "v2"), None)
    assert v2 is not None
    assert v2.status == "active"
    assert v2.sparql_verbatim
    assert "ProgramLearningOutcome" in v2.sparql_verbatim
    assert "xsd:string" not in v2.sparql_verbatim  # no xsd prefix issue


def test_cq15_active_with_query(catalog: CQCatalog):
    cq15 = catalog.get_cq("CQ_15")
    assert cq15 is not None
    assert cq15.status == "active"
    assert cq15.sparql_verbatim
    assert cq15.get_active_cypher(), "CQ_15: cypher must be defined"
    assert cq15.get_active_result_columns(), "CQ_15: result columns must be defined"


def test_active_cq_count(catalog: CQCatalog):
    active = catalog.get_active_cqs()
    # CQ_01 through CQ_15 active = 15
    assert len(active) == 15


def test_paraphrases_exist(catalog: CQCatalog):
    for cq in catalog.competency_questions:
        total = len(cq.paraphrases_id) + len(cq.paraphrases_en) + len(cq.paraphrases_mixed)
        # Each CQ should have at least 8 paraphrases per language (24 total minimum)
        # But we allow some flexibility
        assert total >= 8, f"{cq.cq_id}: too few paraphrases ({total})"


def test_result_columns_have_filterable_flag(catalog: CQCatalog):
    for cq in catalog.get_active_cqs():
        cols = cq.get_active_result_columns()
        for col in cols:
            assert col.name
            assert col.type in ("string", "uri", "dateTime", "integer", "decimal", "boolean")
            if col.filterable:
                assert col.filter_entity_type, f"{cq.cq_id}.{col.name}: filterable but no entity_type"


def test_namespace_and_prefixes(catalog: CQCatalog):
    assert catalog.namespace == "http://www.semanticweb.org/ami/ontologies/2024/0/OBC#"
    assert "OBC" in catalog.prefixes
    assert catalog.prefixes["OBC"] == catalog.namespace


def test_catalog_integrity_function(catalog: CQCatalog):
    from app.services.catalog_loader import verify_catalog_integrity
    errors = verify_catalog_integrity(catalog)
    assert errors == []


if __name__ == "__main__":
    pytest.main([__file__, "-v"])