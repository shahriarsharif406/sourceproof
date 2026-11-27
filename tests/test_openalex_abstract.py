from app.sources import clean_abstract, crossref, openalex
from tests.conftest import fixture


def test_rebuild_abstract_exact_string():
    inv = fixture("openalex_work.json")["abstract_inverted_index"]
    assert openalex.rebuild_abstract(inv) == "Record temperatures triggered a mass bleaching episode. It a wide area."
    assert openalex.rebuild_abstract(None) == ""


def test_openalex_normalize():
    rec = openalex.normalize(fixture("openalex_work.json"))
    assert rec["doi"] == "10.9999/test.1" and rec["authors"] == ["Hughes", "Kerry"] and rec["year"] == 2017
    assert rec["venue"] == "Test Journal"


def test_crossref_jats_is_stripped():
    rec = crossref.normalize(fixture("crossref_work.json")["message"])
    assert rec["abstract"] == "Record temperatures triggered a mass bleaching episode. It affected many reefs & their fish."
    assert rec["url"] == "https://doi.org/10.9999/test.1" and rec["authors"] == ["Hughes", "Kerry"]


def test_clean_abstract_drops_leading_word():
    assert clean_abstract("Abstract: Hello   world") == "Hello world"
    assert clean_abstract("") is None
