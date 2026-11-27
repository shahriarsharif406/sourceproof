from __future__ import annotations

from typing import Optional
from urllib.parse import quote

from .. import cache, faults
from ..config import settings
from ..http import SourceError, request_json
from ..match import norm
from . import clean_abstract, norm_doi, surname_of

BASE = "https://api.semanticscholar.org/graph/v1/paper"
FIELDS = "title,abstract,year,authors,url,externalIds,venue"


def _headers() -> dict:
    return {"x-api-key": settings.S2_API_KEY} if settings.S2_API_KEY else {}


def _fault() -> None:
    if faults.is_active("all_sources_down"):
        faults.mark("all_sources_down", "resolve", "semantic_scholar")
        raise SourceError("semantic_scholar", "server", "injected: all sources down")


def normalize(p: dict) -> dict:
    doi = norm_doi((p.get("externalIds") or {}).get("DOI"))
    return {
        "source": "semantic_scholar", "doi": doi, "title": p.get("title") or "",
        "authors": [surname_of(a.get("name", "")) for a in p.get("authors", []) if a.get("name")],
        "year": p.get("year"), "venue": p.get("venue") or None,
        "url": f"https://doi.org/{doi}" if doi else (p.get("url") or ""),
        "work_type": None, "abstract": clean_abstract(p.get("abstract")),
    }


async def get_by_doi(doi: str) -> Optional[dict]:
    _fault()
    hit = cache.get("s2_doi", doi)
    if hit is not None:
        return None if hit.get("_none") else hit
    res = await request_json(f"{BASE}/DOI:{quote(doi, safe='/')}", params={"fields": FIELDS},
                             headers=_headers(), source="semantic_scholar")
    if res.data is None:
        cache.set("s2_doi", doi, {"_none": True})
        return None
    rec = normalize(res.data)
    cache.set("s2_doi", doi, rec)
    return rec


async def search(query: str) -> list[dict]:
    _fault()
    key = norm(query)
    hit = cache.get("s2_q", key)
    if hit is not None:
        return hit.get("items", [])
    res = await request_json(f"{BASE}/search", params={"query": query, "limit": 5, "fields": FIELDS},
                             headers=_headers(), source="semantic_scholar")
    items = [normalize(p) for p in (res.data or {}).get("data", [])]
    cache.set("s2_q", key, {"items": items})
    return items
