from __future__ import annotations

from typing import Optional

from .. import cache, faults
from ..config import settings
from ..http import SourceError, request_json
from ..match import norm
from . import clean_abstract, norm_doi, surname_of

BASE = "https://api.openalex.org/works"
SELECT = "id,doi,title,authorships,publication_year,primary_location,type,abstract_inverted_index"


def rebuild_abstract(inv: Optional[dict]) -> str:
    if not inv:
        return ""
    n = max(p for ps in inv.values() for p in ps) + 1
    words = [""] * n
    for w, ps in inv.items():
        for p in ps:
            words[p] = w
    return " ".join(w for w in words if w)


def _params(extra: dict) -> dict:
    p = dict(extra)
    if settings.OPENALEX_API_KEY:
        p["api_key"] = settings.OPENALEX_API_KEY
    if settings.CONTACT_EMAIL:
        p["mailto"] = settings.CONTACT_EMAIL
    return p


def _fault() -> None:
    if faults.is_active("all_sources_down"):
        faults.mark("all_sources_down", "resolve", "openalex")
        raise SourceError("openalex", "server", "injected: all sources down")


def normalize(w: dict) -> dict:
    doi = norm_doi(w.get("doi"))
    loc = w.get("primary_location") or {}
    src = (loc.get("source") or {}).get("display_name")
    authors = [surname_of((a.get("author") or {}).get("display_name", "")) for a in w.get("authorships", [])]
    return {
        "source": "openalex", "doi": doi, "title": w.get("title") or "",
        "authors": [a for a in authors if a], "year": w.get("publication_year"), "venue": src,
        "url": f"https://doi.org/{doi}" if doi else (w.get("id") or ""),
        "work_type": w.get("type"),
        "abstract": clean_abstract(rebuild_abstract(w.get("abstract_inverted_index"))),
    }


async def get_by_doi(doi: str) -> Optional[dict]:
    _fault()
    hit = cache.get("openalex_doi", doi)
    if hit is not None:
        return None if hit.get("_none") else hit
    res = await request_json(f"{BASE}/doi:{doi}", params=_params({"select": SELECT}), source="openalex")
    if res.data is None:
        cache.set("openalex_doi", doi, {"_none": True})
        return None
    rec = normalize(res.data)
    cache.set("openalex_doi", doi, rec)
    return rec


async def search(query: str) -> list[dict]:
    _fault()
    key = norm(query)
    hit = cache.get("openalex_q", key)
    if hit is not None:
        return hit.get("items", [])
    res = await request_json(BASE, params=_params({"search": query, "per-page": 5, "select": SELECT}), source="openalex")
    items = [normalize(w) for w in (res.data or {}).get("results", [])]
    cache.set("openalex_q", key, {"items": items})
    return items
