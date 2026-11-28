"""verify_one / verify_events orchestration. verify_one never raises."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
import uuid
from typing import AsyncIterator, Callable, Optional

from . import cache, faults, judge as judge_mod, llm, parse as parse_mod
from .config import settings
from .context import RunContext, get_ctx, set_ctx
from .faults import Faults
from .http import SourceError
from .match import ACCEPT, CANDIDATE_MIN, match_score, norm
from .schemas import (Candidate, CitationResult, PaperRecord, ParsedCitation, ReasonCode, StepTrace,
                      Verdict, VerifyRequest, VerifySummary)
from .sources import crossref, openalex, semantic_scholar as s2

log = logging.getLogger("sourceproof")
SOURCES = [("crossref", crossref), ("openalex", openalex), ("semantic_scholar", s2)]


class NoCitations(Exception):
    pass


class TooMany(Exception):
    def __init__(self, n: int):
        super().__init__(f"{n} citations found; the limit is {settings.MAX_CITATIONS}")
        self.n = n


def _ms(t0: float) -> int:
    return int((time.perf_counter() - t0) * 1000)


def to_paper(rec: dict, score: float) -> PaperRecord:
    return PaperRecord(source=rec["source"], doi=rec.get("doi"), title=rec.get("title") or "",
                       authors=rec.get("authors") or [], year=rec.get("year"), venue=rec.get("venue"),
                       url=rec.get("url") or (f"https://doi.org/{rec['doi']}" if rec.get("doi") else ""),
                       work_type=rec.get("work_type"), match_score=round(score, 3))


def query_for(c: ParsedCitation) -> str:
    return c.title or c.ref_raw


def sources_unavailable_reason(errors: list[SourceError]) -> tuple[str, bool]:
    if errors and all(e.kind == "demo_seed" for e in errors):
        return ("Demo-seed mode: this reference is not in the seeded demo data and no network calls are made. "
                "Set GEMINI_API_KEY to check it live.", False)
    return ("Scholarly sources were busy or unreachable, so we could not check this one. Try again.", True)


# ------------------------------------------------------------------ resolve
async def _timed(step: str, name: str, coro):
    ctx = get_ctx()
    h0 = ctx.cache_hits
    t0 = time.perf_counter()
    try:
        out = await coro
    except SourceError:
        raise
    cached = ctx.cache_hits > h0
    ctx.add(StepTrace(step=step, source=name, status="cached" if cached else ("ok" if out else "miss"), ms=_ms(t0)))
    return out


async def resolve(c: ParsedCitation):
    """Return (paper_rec|None, candidates, errors, answered_count)."""
    ctx = get_ctx()
    errors: list[SourceError] = []
    answered = 0
    if c.doi:
        for name, mod in SOURCES:
            try:
                rec = await _timed("resolve", name, mod.get_by_doi(c.doi))
            except SourceError as e:
                errors.append(e)
                ctx.add(StepTrace(step="resolve", source=name, status="fallback", note=f"{e.kind}; trying next source"))
                continue
            answered += 1
            if rec:
                return rec, 1.0, [], errors, answered
        if not c.title:
            return None, 0.0, [], errors, answered
    # bibliographic search: try every source until one gives an accepted match
    q = query_for(c)
    best_cands: list[Candidate] = []
    for name, mod in SOURCES:
        try:
            items = await _timed("resolve", name, mod.search(q))
        except SourceError as e:
            errors.append(e)
            ctx.add(StepTrace(step="resolve", source=name, status="fallback", note=f"{e.kind}; trying next source"))
            continue
        answered += 1
        scored = sorted(((match_score(i, c.title, c.authors, c.year, c.ref_raw), i) for i in items),
                        key=lambda t: t[0], reverse=True)
        if scored and scored[0][0] >= ACCEPT:
            return scored[0][1], scored[0][0], [], errors, answered
        for s, i in scored:
            if CANDIDATE_MIN <= s < ACCEPT:
                best_cands.append(Candidate(title=i["title"], doi=i.get("doi"), year=i.get("year"),
                                            url=i.get("url") or "", match_score=round(s, 3)))
        if scored:
            ctx.add(StepTrace(step="resolve", source=name, status="fallback", note="no accepted match; trying next source"))
    best_cands.sort(key=lambda x: x.match_score, reverse=True)
    return None, 0.0, best_cands[:3], errors, answered


# ------------------------------------------------------------------ abstract
_STOP = {"the","and","for","with","from","that","this","into","using","via","are","its","their","than"}


def abstract_plausible(abstract: str, title: Optional[str]) -> bool:
    """Guard against source records whose abstract belongs to another paper (seen live: an OpenAlex
    record for DDPM carried a methylation paper's text). Require some of the title's content words."""
    words = [w for w in norm(title).split() if len(w) > 3 and w not in _STOP]
    if len(words) < 2:
        return True
    low = norm(abstract[:600])  # a real abstract names its own topic early; stray text is judged on its opening
    hits = sum(1 for w in set(words) if w in low)
    return hits / len(set(words)) >= 0.5


async def get_abstract(paper: dict) -> tuple[Optional[str], Optional[str], list[SourceError]]:
    ctx = get_ctx()
    if faults.is_active("no_abstract"):
        faults.mark("no_abstract", "abstract", None, "abstract lookup returns nothing (injected)")
        return None, None, []
    doi = paper.get("doi")
    key = doi or paper.get("url") or paper.get("title")
    hit = cache.get("abstract", key) if key else None
    if hit and hit.get("abstract") and abstract_plausible(hit["abstract"], paper.get("title")):
        ctx.add(StepTrace(step="abstract", source=hit.get("source"), status="cached"))
        return hit["abstract"], hit.get("source"), []
    errors: list[SourceError] = []
    if doi:
        for name, mod in (("openalex", openalex), ("semantic_scholar", s2)):
            try:
                rec = await _timed("abstract", name, mod.get_by_doi(doi))
            except SourceError as e:
                errors.append(e)
                ctx.add(StepTrace(step="abstract", source=name, status="fallback", note=e.kind))
                continue
            if rec and rec.get("abstract"):
                if not abstract_plausible(rec["abstract"], paper.get("title")):
                    ctx.add(StepTrace(step="abstract", source=name, status="fallback", note="abstract does not match the paper title; trying next source"))
                    continue
                cache.set("abstract", key, {"abstract": rec["abstract"], "source": name})
                return rec["abstract"], name, errors
        if paper["source"] == "crossref":
            rec = paper
        else:
            try:
                rec = await _timed("abstract", "crossref", crossref.get_by_doi(doi))
            except SourceError as e:
                errors.append(e)
                rec = None
        if rec and rec.get("abstract") and abstract_plausible(rec["abstract"], paper.get("title")):
            cache.set("abstract", key, {"abstract": rec["abstract"], "source": "crossref"})
            return rec["abstract"], "crossref", errors
    elif paper.get("abstract"):
        cache.set("abstract", key, {"abstract": paper["abstract"], "source": paper["source"]})
        return paper["abstract"], paper["source"], errors
    return None, None, errors


# ------------------------------------------------------------------ verify_one
def _result(c, verdict, rc, reason, ctx, **kw) -> CitationResult:
    return CitationResult(id=c.id, citation=c, verdict=verdict, reason_code=rc, reason=reason,
                          trace=list(ctx.trace), cached=(ctx.live_calls == 0 and ctx.cache_hits > 0),
                          seeded=ctx.seeded, **kw)


async def verify_one(c: ParsedCitation, faults_obj: Optional[Faults] = None, use_cache: bool = True,
                     parse_source: str = "regex", emit: Optional[Callable[[dict], None]] = None,
                     model_override: Optional[str] = None, use_llm: bool = True) -> CitationResult:
    ctx = RunContext(citation_id=c.id, faults=faults_obj, use_cache=use_cache, emit=emit, model_override=model_override)
    set_ctx(ctx)
    ctx.trace.append(StepTrace(step="parse", source=parse_source, status="ok", ms=1))

    def step(name):
        if emit:
            emit({"type": "step", "id": c.id, "step": name, "status": "start"})

    try:
        step("resolve")
        rec, score, cands, errors, answered = await resolve(c)
        if rec is None and answered == 0:
            reason, retry = sources_unavailable_reason(errors)
            return _result(c, Verdict.UNVERIFIABLE, ReasonCode.SOURCES_UNAVAILABLE, reason, ctx, retryable=retry)
        if rec is None:
            return _result(c, Verdict.NOT_FOUND, ReasonCode.NOT_IN_INDEXES,
                           "We could not find this reference in Crossref, OpenAlex or Semantic Scholar. "
                           "Books, reports and web pages are often missing from these indexes, so this is not proof it is fake.",
                           ctx, candidates=cands)
        paper = to_paper(rec, score)
        step("abstract")
        abstract, abs_src, aerrors = await get_abstract(rec)
        if not abstract:
            if aerrors and not faults.is_active("no_abstract"):
                reason, retry = sources_unavailable_reason(aerrors)
                return _result(c, Verdict.UNVERIFIABLE, ReasonCode.SOURCES_UNAVAILABLE, reason, ctx, paper=paper, retryable=retry)
            return _result(c, Verdict.UNVERIFIABLE, ReasonCode.NO_ABSTRACT,
                           "No abstract is available for this paper, so we cannot check the claim. Open the paper to check it yourself.",
                           ctx, paper=paper)
        if len(abstract) < 200:
            return _result(c, Verdict.UNVERIFIABLE, ReasonCode.ABSTRACT_TOO_SHORT,
                           "The abstract is too short to judge the claim. Open the paper to check it yourself.",
                           ctx, paper=paper, abstract=abstract, abstract_source=abs_src)
        step("judge")
        t0 = time.perf_counter()
        h0 = ctx.cache_hits
        try:
            j = await judge_mod.judge(c.sentence, abstract)
        except llm.LLMUnavailable as e:
            ctx.add(StepTrace(step="judge", source="gemini", status="error", ms=_ms(t0), note=str(e)[:160]))
            return _result(c, Verdict.UNVERIFIABLE, ReasonCode.LLM_UNAVAILABLE, str(e), ctx, paper=paper,
                           abstract=abstract, abstract_source=abs_src, retryable=e.retryable)
        if j is None:
            ctx.add(StepTrace(step="judge", source="gemini", status="error", attempts=2, ms=_ms(t0), note="invalid JSON after repair retry"))
            return _result(c, Verdict.UNVERIFIABLE, ReasonCode.LLM_INVALID_JSON,
                           "The AI's answer was unreadable, so we did not guess.", ctx, paper=paper,
                           abstract=abstract, abstract_source=abs_src)
        ctx.add(StepTrace(step="judge", source="gemini" if ctx.cache_hits == h0 else "cache",
                          status="ok" if ctx.cache_hits == h0 else "cached", ms=_ms(t0)))
        cal = judge_mod.calibrate(j, abstract)
        return _result(c, cal.verdict, cal.reason_code, cal.reason, ctx, confidence=cal.confidence, paper=paper,
                       abstract=abstract, abstract_source=abs_src, evidence_quote=cal.evidence_quote,
                       evidence_span=cal.evidence_span, why=cal.why, judgement=j)
    except Exception:  # noqa: BLE001 - never raise per citation
        log.exception("verify_one failed for %s", c.id)
        return _result(c, Verdict.UNVERIFIABLE, ReasonCode.SOURCES_UNAVAILABLE,
                       "Unexpected error; try again.", ctx, retryable=True)


# ------------------------------------------------------------------ verify_events
def normalise_text(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def input_hash(t: str) -> str:
    return hashlib.sha256(normalise_text(t).encode()).hexdigest()


async def prepare(req: VerifyRequest):
    """Parse (or reuse client parse). Raises NoCitations / TooMany."""
    if req.citations:
        cits, warnings, src = list(req.citations), [], "client"
    else:
        pr = await parse_mod.parse(req.text, req.mode)
        cits, warnings, src = pr.citations, pr.warnings, pr.source
    if not cits:
        raise NoCitations()
    if len(cits) > settings.MAX_CITATIONS:
        raise TooMany(len(cits))
    return cits, warnings, src


async def verify_events(req: VerifyRequest, faults_obj: Optional[Faults] = None,
                        extra_warnings: Optional[list[str]] = None) -> AsyncIterator[dict]:
    t0 = time.perf_counter()
    cits, warnings, src = await prepare(req)
    warnings = (extra_warnings or []) + warnings
    if faults_obj is not None:
        faults_obj.first_id = cits[0].id
    yield {"type": "parsed", "citations": [c.model_dump() for c in cits], "warnings": warnings}
    todo = [c for c in cits if not req.only_ids or c.id in req.only_ids]
    q: asyncio.Queue = asyncio.Queue()
    sem = asyncio.Semaphore(3)

    async def run(c: ParsedCitation):
        async with sem:
            res = await verify_one(c, faults_obj, req.use_cache, src, emit=q.put_nowait,
                                   model_override=(req.model if settings.ENABLE_FAULTS else None))
        q.put_nowait({"type": "result", "result": res})

    tasks = [asyncio.create_task(run(c)) for c in todo]
    results: list[CitationResult] = []
    try:
        while len(results) < len(todo):
            ev = await q.get()
            if ev["type"] == "result":
                results.append(ev["result"])
                yield {"type": "result", "result": ev["result"].model_dump(mode="json")}
            else:
                yield ev
    finally:
        for t in tasks:
            t.cancel()
    counts = {v: 0 for v in Verdict}
    for r in results:
        counts[r.verdict] += 1
    summary = VerifySummary(total=len(results), counts=counts, elapsed_ms=_ms(t0),
                            cache_hits=sum(1 for r in results if r.cached),
                            model=("demo-seed (recorded)" if settings.is_demo else settings.GEMINI_MODEL),
                            run_id=str(uuid.uuid4()), input_hash=input_hash(req.text), data_mode=settings.data_mode)
    order = {c.id: i for i, c in enumerate(cits)}
    results.sort(key=lambda r: order.get(r.id, 0))
    yield {"type": "done", "summary": summary.model_dump(mode="json"), "_results": results}


async def run_request(req: VerifyRequest, faults_obj: Optional[Faults] = None):
    """Run to completion. Returns (results, summary dict, warnings). Used by eval scripts."""
    results, summary, warnings = [], None, []
    async for ev in verify_events(req, faults_obj):
        if ev["type"] == "parsed":
            warnings = ev["warnings"]
        elif ev["type"] == "done":
            results, summary = ev["_results"], ev["summary"]
    return results, summary, warnings
