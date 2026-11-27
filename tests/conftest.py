import json
import re
from pathlib import Path

import httpx
import pytest
import respx

from app import cache, http as http_mod, llm
from app.config import settings

FIX = Path(__file__).parent / "fixtures"
ABSTRACT = ("We tested whether a short intervention changes outcomes in 200 participants over twelve weeks. "
            "Participants in the treatment group improved by 20% relative to controls on the primary measure. "
            "The effect was largest among participants with the lowest baseline scores and persisted at follow-up. "
            "These results suggest the intervention is effective for a broad group of adults in similar settings.")


def fixture(name: str) -> dict:
    return json.loads((FIX / name).read_text())


def crossref_item(doi, title, year=2019, authors=("Smith", "Jones"), abstract=None):
    d = {"DOI": doi, "title": [title], "author": [{"family": a} for a in authors], "issued": {"date-parts": [[year]]},
         "container-title": ["Test Journal"], "type": "journal-article", "URL": f"http://dx.doi.org/{doi}"}
    if abstract:
        d["abstract"] = abstract
    return d


def openalex_work(doi, title, year=2019, authors=("Smith", "Jones"), abstract=ABSTRACT):
    inv = {}
    for i, w in enumerate(abstract.split()) if abstract else []:
        inv.setdefault(w, []).append(i)
    return {"id": "https://openalex.org/W9", "doi": f"https://doi.org/{doi}", "title": title,
            "authorships": [{"author": {"display_name": f"A. {a}"}} for a in authors], "publication_year": year,
            "primary_location": {"source": {"display_name": "Test Journal"}}, "type": "article",
            "abstract_inverted_index": inv or None}


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "CACHE_PATH", str(tmp_path / "cache.sqlite"))
    monkeypatch.setattr(settings, "CACHE_SEED_PATH", str(tmp_path / "no_seed.sqlite"))
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(settings, "DEMO_SEED", "0")
    monkeypatch.setattr(settings, "ENABLE_FAULTS", False)
    monkeypatch.setattr(settings, "LLM_RPM", 100000)
    monkeypatch.setattr(settings, "GEMINI_MODEL", "test-model")

    async def nosleep(_):
        return None
    monkeypatch.setattr(http_mod, "_sleep", nosleep)
    monkeypatch.setattr(llm, "_sleep", nosleep)
    http_mod._client = None
    yield


@pytest.fixture
def mock():
    """respx router that blocks every real host (unmatched requests raise)."""
    with respx.mock(assert_all_called=False) as r:
        yield r


def gemini_ok(label="SUPPORTED", quote=None, conf=0.9, reason="The abstract matches."):
    quote = ABSTRACT.split(". ")[1] + "." if quote is None else quote
    body = {"candidates": [{"content": {"parts": [{"text": json.dumps(
        {"label": label, "evidence_quote": quote, "reason": reason, "confidence": conf})}]}}]}
    return httpx.Response(200, json=body)


def gemini_text(text):
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


@pytest.fixture
def world(mock):
    """Three real-looking DOIs resolvable on crossref+openalex; Gemini returns SUPPORTED."""
    dois = {f"10.9999/t{i}": f"Intervention study number {i} of adults" for i in (1, 2, 3)}
    for doi, title in dois.items():
        mock.get(f"https://api.crossref.org/works/{doi}").respond(200, json={"message": crossref_item(doi, title)})
        mock.get(f"https://api.openalex.org/works/doi:{doi}").respond(200, json=openalex_work(doi, title))
        mock.get(f"https://api.semanticscholar.org/graph/v1/paper/DOI:{doi}").respond(404)
    route = mock.post(re.compile(r"https://generativelanguage\.googleapis\.com/.*")).mock(side_effect=lambda req: gemini_ok())
    mock.llm_route = route
    mock.dois = list(dois)
    return mock


PAIRS_TEXT = "\n".join(f"Intervention number {i} improves outcomes for adults. [Smith et al., 2019, 10.9999/t{i}]" for i in (1, 2, 3))
