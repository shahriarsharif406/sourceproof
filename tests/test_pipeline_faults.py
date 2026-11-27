import pytest

from app import pipeline
from app.config import settings
from app.faults import Faults
from app.schemas import ReasonCode, VerifyRequest, Verdict
from tests.conftest import PAIRS_TEXT


@pytest.fixture(autouse=True)
def faults_on(monkeypatch):
    monkeypatch.setattr(settings, "ENABLE_FAULTS", True)


async def run(faults=None, **kw):
    req = VerifyRequest(text=PAIRS_TEXT, mode="pairs", **kw)
    results = []
    async for ev in pipeline.verify_events(req, Faults.parse(faults) if faults else None):
        if ev["type"] == "done":
            results = ev["_results"]
    return results


def test_fault_targeting_syntax():
    f = Faults.parse("crossref_429,llm_malformed@c2,all_sources_down:all,bogus")
    assert f.unknown == ["bogus"]
    assert f.active("crossref_429", "c1") and not f.active("crossref_429", "c2")
    assert f.active("llm_malformed", "c2") and not f.active("llm_malformed", "c1")
    assert f.active("all_sources_down", "c3")


async def test_baseline_all_supported(world):
    rs = await run()
    assert [r.verdict for r in rs] == [Verdict.SUPPORTED] * 3 and not any(r.cached for r in rs)


async def test_a_crossref_429_falls_back_to_openalex(world):
    rs = await run("crossref_429")
    r = rs[0]
    assert r.verdict == Verdict.SUPPORTED and r.paper.source == "openalex"
    statuses = [(t.status, t.source) for t in r.trace]
    assert statuses.count(("retry", "crossref")) == 3 and ("fallback", "crossref") in statuses
    assert any(t.status == "injected_fault" for t in r.trace)
    assert not any(t.status == "injected_fault" for t in rs[1].trace)  # only first citation targeted


async def test_b_all_sources_down_on_c2_only_and_retry_fixes_it(world):
    rs = await run("all_sources_down@c2")
    assert [r.verdict for r in rs] == [Verdict.SUPPORTED, Verdict.UNVERIFIABLE, Verdict.SUPPORTED]
    assert rs[1].reason_code == ReasonCode.SOURCES_UNAVAILABLE and rs[1].retryable
    before = [rs[0].model_dump(), rs[2].model_dump()]
    # retry failed only, no fault
    req = VerifyRequest(text=PAIRS_TEXT, mode="pairs", only_ids=["c2"], use_cache=True)
    out = []
    async for ev in pipeline.verify_events(req, None):
        if ev["type"] == "done":
            out = ev["_results"]
    assert len(out) == 1 and out[0].id == "c2" and out[0].verdict == Verdict.SUPPORTED
    assert before[0]["verdict"] == "SUPPORTED" and before[1]["verdict"] == "SUPPORTED"


async def test_c_llm_malformed_gives_invalid_json_verdict(world):
    rs = await run("llm_malformed@c1")
    assert rs[0].verdict == Verdict.UNVERIFIABLE and rs[0].reason_code == ReasonCode.LLM_INVALID_JSON
    assert rs[0].paper is not None and "unreadable" in rs[0].reason
    assert rs[1].verdict == Verdict.SUPPORTED and rs[2].verdict == Verdict.SUPPORTED
    assert any(t.status == "injected_fault" for t in rs[0].trace)


async def test_d_no_abstract_keeps_paper_url(world):
    rs = await run("no_abstract:all")
    assert all(r.reason_code == ReasonCode.NO_ABSTRACT and r.paper.url.startswith("https://doi.org/") for r in rs)


async def test_faults_are_never_cached(world):
    await run("all_sources_down@c2")
    rs = await run()  # c2 must now resolve for real, not from a poisoned cache
    assert rs[1].verdict == Verdict.SUPPORTED


async def test_faults_ignored_when_disabled(world, monkeypatch):
    monkeypatch.setattr(settings, "ENABLE_FAULTS", False)
    rs = await run("all_sources_down:all")
    assert all(r.verdict == Verdict.SUPPORTED for r in rs)


async def test_real_source_outage_is_f1_not_crash(mock):
    import httpx
    for host in ("api.crossref.org", "api.openalex.org", "api.semanticscholar.org"):
        mock.get(url__startswith=f"https://{host}").mock(side_effect=httpx.ReadTimeout("t"))
    rs = await run()
    assert all(r.reason_code == ReasonCode.SOURCES_UNAVAILABLE and r.retryable for r in rs)
