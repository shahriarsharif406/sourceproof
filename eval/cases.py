"""`python -m eval.cases` -> eval/cases.md : R2 case table + R3 fault runs (SPEC section 8, EVAL_PLAN 5-6)."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from app import cache, pipeline
from app.config import settings
from app.faults import Faults
from app.schemas import VerifyRequest

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "eval" / "cases"


async def run(text: str, mode: str, faults: str | None = None, only_ids=None, use_cache=True):
    req = VerifyRequest(text=text, mode=mode, only_ids=only_ids, use_cache=use_cache)
    return await pipeline.run_request(req, Faults.parse(faults) if faults else None)


def verdicts(rs) -> dict:
    return {r.id: r.verdict.value for r in rs}


def row(*cells) -> str:
    return "| " + " | ".join(str(c) for c in cells) + " |"


async def main_async() -> str:
    settings.ENABLE_FAULTS = True  # local script only; never changes server config
    cache.init_cache()
    exp = json.loads((CASES / "expected.json").read_text())
    c1 = (CASES / "case1.txt").read_text()
    c2 = (CASES / "case2.txt").read_text()
    out = ["# R2 cases and R3 failure injection", "", f"Mode: **{settings.data_mode}**" + (
        " (seeded demo data, not live: fixtures are invented papers; this proves the pipeline, not real-world accuracy)"
        if settings.is_demo else ""), ""]
    ok_all = []

    out += ["## R2 case table", "", row("Case", "Expected", "Actual", "Pass", "elapsed ms", "cache hits"), row(*["---"] * 6)]
    r1, s1, _ = await run(c1, "essay")
    a1 = verdicts(r1)
    p1 = a1 == exp["case1"]["expected"]
    out.append(row("1 Ordinary (essay)", exp["case1"]["expected"], a1, "PASS" if p1 else "FAIL", s1["elapsed_ms"], f"{s1['cache_hits']}/{s1['total']}"))
    r2, s2, _ = await run(c2, "pairs")
    a2 = verdicts(r2)
    p2 = a2 == exp["case2"]["expected"]
    out.append(row("2 Ordinary, pairs mode", exp["case2"]["expected"], a2, "PASS" if p2 else "FAIL", s2["elapsed_ms"], f"{s2['cache_hits']}/{s2['total']}"))
    r3, s3, _ = await run(c1, "essay")
    same = [(r.verdict, r.confidence) for r in r1] == [(r.verdict, r.confidence) for r in r3]
    p3 = same and s3["cache_hits"] == s3["total"] and s3["input_hash"] == s1["input_hash"] and s3["elapsed_ms"] < 3000
    out.append(row("3 Repeat of case 1", "identical verdicts+confidences, cache_hits == total, < 3 s", f"identical={same}", "PASS" if p3 else "FAIL", s3["elapsed_ms"], f"{s3['cache_hits']}/{s3['total']}"))
    c4 = CASES / "case4.txt"
    if c4.exists():
        r4, s4, w4 = await run(c4.read_text(), "essay")
        out.append(row("4 Demanding (12 cites)", "all 12 returned, no request error", f"{s4['total']} returned; counts {s4['counts']}", "PASS" if s4["total"] == 12 else "FAIL", s4["elapsed_ms"], f"{s4['cache_hits']}/{s4['total']}"))
    else:
        out.append(row("4 Demanding (12 cites)", "see EVAL_PLAN 5", "NOT RUN: needs live data (`python -m eval.build_dataset --cases`)", "NOT RUN", "-", "-"))
    ok_all += [p1, p2, p3]
    if settings.is_demo:
        out += ["", "Note: in DEMO-SEED mode every lookup is served from the committed seed, so even the 'first' run of case 1 is a cache read; a true cold-cache timing needs live mode."]

    out += ["", "## R3 failure injection", "", row("Test", "Fault", "Observed", "Pass"), row(*["---"] * 4)]
    # F1a
    ra, _, _ = await run(c1, "essay", "crossref_429:all")
    traces = [t for t in ra[0].trace]
    retries = sum(1 for t in traces if t.status == "retry" and t.source == "crossref")
    fb = any(t.status == "fallback" and t.source == "crossref" for t in traces)
    pa = verdicts(ra) == a1 and retries == 3 and fb
    out.append(row("F1a source rate-limit", "crossref_429:all", f"verdicts equal case 1: {verdicts(ra) == a1}; c1 crossref retries={retries}, fallback={fb}", "PASS" if pa else "FAIL"))
    # F1b
    rb, _, _ = await run(c1, "essay", "all_sources_down@c4")
    keep = all(rb[i].model_dump(exclude={"trace"}) == r1[i].model_dump(exclude={"trace"}) for i in (0, 1, 2, 4, 5)) if rb[3].id == "c4" else False
    flagged = rb[3].reason_code.value == "sources_unavailable" and rb[3].retryable
    rb2, _, _ = await run(c1, "essay", None, only_ids=["c4"])
    fixed = len(rb2) == 1 and rb2[0].verdict == r1[3].verdict
    pb = keep and flagged and fixed
    out.append(row("F1b all sources down on c4", "all_sources_down@c4", f"c4={rb[3].verdict.value}/{rb[3].reason_code.value} retryable={rb[3].retryable}; other results unchanged={keep}; retry-failed-only restores c4={fixed} ({rb2[0].verdict.value})", "PASS" if pb else "FAIL"))
    # F2
    rc, _, _ = await run(c2, "pairs", "llm_malformed@c2")
    others = all(rc[i].verdict == r2[i].verdict for i in (0, 2, 3, 4))
    pc = rc[1].reason_code.value == "llm_invalid_json" and rc[1].verdict.value == "UNVERIFIABLE" and others
    out.append(row("F2 malformed LLM JSON", "llm_malformed@c2", f"c2={rc[1].verdict.value}/{rc[1].reason_code.value}; others unaffected={others}", "PASS" if pc else "FAIL"))
    # F3
    rd, _, _ = await run(c1, "essay", "no_abstract@c1")
    pd = rd[0].reason_code.value == "no_abstract" and bool(rd[0].paper and rd[0].paper.url)
    out.append(row("F3 no abstract", "no_abstract@c1", f"c1={rd[0].verdict.value}/{rd[0].reason_code.value}; paper.url={rd[0].paper.url if rd[0].paper else None}; book-like c5={rd[4].reason_code.value}", "PASS" if pd else "FAIL"))
    ok_all += [pa, pb, pc, pd]
    out += ["", f"Overall: {'ALL PASS' if all(ok_all) else 'SOME FAILED'} ({sum(ok_all)}/{len(ok_all)} checks run)", ""]
    text = "\n".join(out)
    (ROOT / "eval" / ("cases_demo.md" if settings.is_demo else "cases.md")).write_text(text)
    print(text)
    return text


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
