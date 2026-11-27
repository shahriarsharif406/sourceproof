from __future__ import annotations

from typing import Optional
from urllib.parse import quote

from .. import cache, faults
from ..config import settings
from ..context import get_ctx
from ..http import SourceError, request_json
from ..match import norm
from . import clean_abstract, norm_doi

BASE = "https://api.crossref.org/works"
SELECT = "DOI,title,author,issued,container-title,type,URL,abstract"


def _headers() -> dict:
    mail = settings.CONTACT_EMAIL or "anonymous@example.org"
    return {"User-Agent": f"SourceProof/1.0 (mailto:{mail})"}


def _fault() -> None:
    if faults.is_active("all_sources_down"):
        faults.mark("all_sources_down", "resolve", "crossref")
        raise SourceError("crossref", "server", "injected: all sources down")
    if faults.is_active("crossref_429"):
        ctx = get_ctx()
        from ..schemas import StepTrace
        for a in (1, 2, 3):
            ctx.add(StepTrace(step="resolve", source="crossref", status="retry", attempts=a, note="rate_limited (injected)"))
        faults.mark("crossref_429", "resolve", "crossref", "injected 429 on every attempt")
        raise SourceError("crossref", "rate_limited", "injected 429")


def normalize(item: dict) -> dict:
    authors = [a.get("family") or a.get("name", "") for a in item.get("author", []) if a.get("family") or a.get("name")]
    parts = (item.get("issued") or {}).get("date-parts") or [[None]]
    year = parts[0][0] if parts and parts[0] else None
    doi = norm_doi(item.get("DOI"))
    return {
        "source": "crossref", "doi": doi,
        "title": (item.get("title") or [""])[0],
        "authors": authors, "year": year,
        "venue": (item.get("container-title") or [None])[0],
        "url": f"https://doi.org/{doi}" if doi else item.get("URL", ""),
        "work_type": item.get("type"),
        "abstract": clean_abstract(item.get("abstract")),
    }


async def get_by_doi(doi: str) -> Optional[dict]:
    _fault()
    hit = cache.get("crossref_doi", doi)
    if hit is not None:
        return None if hit.get("_none") else hit
    res = await request_json(f"{BASE}/{quote(doi, safe='/')}", headers=_headers(), source="crossref")
    if res.data is None:
        cache.set("crossref_doi", doi, {"_none": True})
        return None
    rec = normalize(res.data.get("message", {}))
    cache.set("crossref_doi", doi, rec)
    return rec


async def search(query: str) -> list[dict]:
    _fault()
    key = norm(query)
    hit = cache.get("crossref_q", key)
    if hit is not None:
        return hit.get("items", [])
    res = await request_json(BASE, params={"query.bibliographic": query, "rows": 5, "select": SELECT},
                             headers=_headers(), source="crossref")
    items = [normalize(i) for i in ((res.data or {}).get("message", {}).get("items", []))]
    cache.set("crossref_q", key, {"items": items})
    return items
