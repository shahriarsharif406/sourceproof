"""Build the 60-item labelled reference set (EVAL_PLAN section 2). NEEDS NETWORK + GEMINI_API_KEY.

    python -m eval.build_dataset                 # stage 1: fetch, verify DOIs, draft claims, write dataset.jsonl + spotcheck.csv
    python -m eval.build_dataset --apply-spotcheck   # stage 2: merge the owner's keep/change/reject decisions
    python -m eval.build_dataset --sample            # write static/sample/essay.json from real items (replaces the seeded sample)
    python -m eval.build_dataset --cases             # write eval/cases/case4.txt (12-citation demanding essay) from the dataset

In DEMO-SEED mode (no key) this refuses to run: it never fabricates a "real" reference set.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import random
import re
from pathlib import Path

from app import cache, llm, parse as parse_mod, pipeline
from app.config import settings
from app.http import SourceError, request_json
from app.schemas import ParsedCitation
from app.sources import crossref, openalex

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "eval" / "dataset.jsonl"
SPOT = ROOT / "eval" / "spotcheck.csv"
POOL = ROOT / "eval" / "_pool.json"
TOPICS = {"biology": "gut microbiome", "education": "formative assessment", "climate": "sea level rise",
          "cs": "neural machine translation", "psychology": "sleep deprivation memory"}
JOURNALS = {"biology": ("Nature Microbiology", "10.1038"), "education": ("Review of Educational Research", "10.3102"),
            "climate": ("Nature Climate Change", "10.1038"), "cs": ("Computational Linguistics", "10.1162"),
            "psychology": ("Psychological Science", "10.1177")}
CLAIM_SYSTEM = ("Write ONE sentence (15-30 words) a university student would write in an essay citing this paper. "
                "Paraphrase the main finding stated in the abstract; do not copy more than 5 consecutive words; do not add "
                "numbers or facts not in the abstract; no citation in the sentence. Return JSON {\"claim\": \"...\"}.")
CLAIM_SCHEMA = {"type": "OBJECT", "properties": {"claim": {"type": "STRING"}}, "required": ["claim"]}
BAD_TITLE = re.compile(r"erratum|correction|retraction|corrigendum", re.I)


def apa(authors: list[str], year, title: str, venue: str | None, doi: str | None) -> str:
    a = ", ".join(f"{s}, A." for s in authors[:3]) or "Anon."
    s = f"{a} ({year}). {title}. {venue or ''}."
    return s + (f" https://doi.org/{doi}" if doi else "")


async def fetch_topic(topic: str, q: str) -> list[dict]:
    params = {"search": q, "filter": "has_abstract:true,type:article,has_doi:true,publication_year:2012-2023,cited_by_count:>100,language:en",
              "sort": "cited_by_count:desc", "per-page": 25, "select": openalex.SELECT}
    if settings.OPENALEX_API_KEY:
        params["api_key"] = settings.OPENALEX_API_KEY
    res = await request_json("https://api.openalex.org/works", params=params, source="openalex")
    out = []
    for w in (res.data or {}).get("results", []):
        rec = openalex.normalize(w)
        rec["openalex_id"] = w.get("id", "")
        ab = rec.get("abstract") or ""
        if 600 <= len(ab) <= 2500 and not BAD_TITLE.search(rec["title"]) and rec["doi"] and rec["authors"]:
            out.append(rec)
    return out


async def crossref_ok(doi: str) -> dict | None:
    try:
        return await crossref.get_by_doi(doi)
    except SourceError:
        return None


async def draft_claim(abstract: str) -> str:
    raw = await llm.generate(CLAIM_SYSTEM, f"ABSTRACT:\n{abstract}", CLAIM_SCHEMA)
    return json.loads(raw)["claim"].strip()


async def next_valid(pool: list[dict]) -> dict | None:
    while pool:
        rec = pool.pop(0)
        cr = await crossref_ok(rec["doi"])
        if cr:
            rec["crossref"] = {k: cr[k] for k in ("title", "authors", "year")}
            return rec
    return None


def fabricate(rng: random.Random, topic: str, i: int, with_doi: bool) -> dict:
    adj = rng.choice(["Longitudinal", "Mixed-methods", "Multicentre", "Cross-national", "Randomised"])
    outcome = rng.choice(["adaptive resilience", "sustained engagement", "long-term outcomes", "predictive validity"])
    study = rng.choice(["cohort study", "field trial", "meta-analysis", "survey"])
    pop = rng.choice(["adolescents", "first-year students", "coastal communities", "clinical cohorts"])
    noun = TOPICS[topic]
    title = f"{adj} {noun} and {outcome}: a {study} of {pop}"
    names = rng.sample(["Smith", "Johnson", "Brown", "Garcia", "Miller", "Davis", "Wilson", "Moore"], 3)
    journal, prefix = JOURNALS[topic]
    doi = f"{prefix}/{rng.choice('abcdef')}{rng.randint(10000, 99999)}-{rng.randint(100, 999)}" if with_doi else None
    return {"title": title, "authors": names, "year": rng.randint(2016, 2022), "venue": journal, "doi": doi}


async def stage1() -> None:
    rng = random.Random(42)
    pools = {}
    for t, q in TOPICS.items():
        pools[t] = await fetch_topic(t, q)
    chosen: dict[str, list[dict]] = {}
    for t in TOPICS:
        got = []
        while len(got) < 6:
            r = await next_valid(pools[t])
            if r is None:
                raise SystemExit(f"Not enough valid records for topic {t}")
            got.append(r)
        chosen[t] = got
    items = []
    spot = []
    for t, recs in chosen.items():
        for n, r in enumerate(recs, 1):
            claim = await draft_claim(r["abstract"])
            ref = {"doi": r["doi"], "title": r["crossref"]["title"], "authors": r["crossref"]["authors"], "year": r["crossref"]["year"], "venue": r["venue"]}
            items.append({"id": f"real-{t[:3]}-{n:02d}", "group": "REAL", "topic": t, "gold": "SUPPORTED", "claim": claim, "ref": ref,
                          "source_paper_id": r["openalex_id"], "claim_paper_id": r["openalex_id"], "with_doi": n % 2 == 1,
                          "claim_origin": "llm_draft", "spotcheck": "pending", "_abstract": r["abstract"]})
    topics = list(TOPICS)
    reals = [i for i in items if i["group"] == "REAL"]
    for k in range(20):
        base = reals[k]
        if k < 15:
            other_topic = topics[(topics.index(base["topic"]) + 2) % 5]
            other = next(i for i in reals if i["topic"] == other_topic and i["id"] not in {m["source_paper_id"] for m in items if m["group"] == "MISMATCH"})
            kind = "cross_topic"
        else:
            other = next(i for i in reals if i["topic"] == base["topic"] and i["id"] != base["id"])
            kind = "same_topic"
        items.append({"id": f"mis-{k + 1:02d}", "group": "MISMATCH", "topic": base["topic"], "gold": "NOT_SUPPORTED", "claim": base["claim"],
                      "ref": other["ref"], "source_paper_id": other["source_paper_id"], "claim_paper_id": base["source_paper_id"],
                      "with_doi": k % 2 == 0, "mismatch_kind": kind, "claim_origin": "llm_draft", "spotcheck": "pending"})
    for k in range(10):
        t = topics[k % 5]
        for _ in range(10):
            f = fabricate(rng, t, k, with_doi=k >= 5)
            c = parse_mod.build_citation(1, "x", apa(f["authors"], f["year"], f["title"], f["venue"], f["doi"]))
            r = await pipeline.verify_one(c, None, True, "eval")
            if r.verdict.value == "NOT_FOUND":
                break
        else:
            raise SystemExit("could not generate a validated-absent fabricated reference")
        claim = await draft_claim(reals[k]["_abstract"])
        items.append({"id": f"fab-{k + 1:02d}", "group": "FABRICATED", "topic": t, "gold": "NOT_FOUND", "claim": claim, "ref": f,
                      "source_paper_id": None, "claim_paper_id": reals[k]["source_paper_id"], "with_doi": f["doi"] is not None,
                      "validated_absent": True, "claim_origin": "llm_draft", "spotcheck": "pending"})
    for it in items:
        r = it["ref"]
        it["ref_string"] = apa(r["authors"], r["year"], r["title"], r.get("venue"), r["doi"] if it["with_doi"] else None)
    with SPOT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "abstract_first_300", "claim", "decision", "edited_claim", "note"])
        for it in items:
            if it["group"] == "REAL":
                w.writerow([it["id"], it["_abstract"][:300], it["claim"], "", "", ""])
    for it in items:
        it.pop("_abstract", None)
    OUT.write_text("\n".join(json.dumps(i, ensure_ascii=False) for i in items) + "\n", encoding="utf-8")
    POOL.write_text(json.dumps({t: p for t, p in pools.items()}))
    print(f"wrote {OUT} ({len(items)} items) and {SPOT}. Read every row of the CSV, fill decision (keep/change/reject), "
          "then run --apply-spotcheck.")


async def apply_spotcheck() -> None:
    items = [json.loads(l) for l in OUT.read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = {r["id"]: r for r in csv.DictReader(SPOT.open(encoding="utf-8"))}
    pool = json.loads(POOL.read_text()) if POOL.exists() else {}
    counts = {"keep": 0, "change": 0, "reject": 0}
    for it in items:
        r = rows.get(it["id"])
        if not r or it["group"] != "REAL":
            continue
        d = (r["decision"] or "").strip().lower()
        if d not in counts:
            raise SystemExit(f"{it['id']}: decision must be keep/change/reject (got {d!r})")
        counts[d] += 1
        it["spotcheck"] = d
        if d == "change":
            it["claim"], it["claim_origin"] = r["edited_claim"].strip(), "human_edited"
        elif d == "reject":
            rec = await next_valid(pool.get(it["topic"], []))
            if rec is None:
                raise SystemExit(f"no replacement for {it['id']}")
            it.update(claim=await draft_claim(rec["abstract"]), claim_origin="llm_draft", spotcheck="pending_after_reject",
                      source_paper_id=rec["openalex_id"], claim_paper_id=rec["openalex_id"],
                      ref={"doi": rec["doi"], "title": rec["crossref"]["title"], "authors": rec["crossref"]["authors"],
                           "year": rec["crossref"]["year"], "venue": rec["venue"]})
            it["ref_string"] = apa(it["ref"]["authors"], it["ref"]["year"], it["ref"]["title"], it["ref"]["venue"], it["ref"]["doi"] if it["with_doi"] else None)
    OUT.write_text("\n".join(json.dumps(i, ensure_ascii=False) for i in items) + "\n", encoding="utf-8")
    print(f"spot-check applied: {counts['keep']} keep / {counts['change']} change / {counts['reject']} reject. "
          "Rejected items were replaced and need a fresh spot-check row.")


def build_sample() -> None:
    items = [json.loads(l) for l in OUT.read_text(encoding="utf-8").splitlines() if l.strip()]
    pick = [next(i for i in items if i["group"] == "REAL" and i["topic"] == t) for t in ("biology", "education", "climate")]
    pick += [next(i for i in items if i["group"] == "MISMATCH"), next(i for i in items if i["group"] == "FABRICATED")]
    sents, refs, exp = [], [], {}
    for n, i in enumerate(pick, 1):
        r = i["ref"]
        sents.append(f"{i['claim'].rstrip('.')} ({r['authors'][0]} et al., {r['year']}).")
        refs.append(i["ref_string"])
        exp[f"c{n}"] = i["gold"]
    sents.append("Cognitive biases shape everyday judgement (Kahneman, 2011).")
    refs.append("Kahneman, D. (2011). Thinking, Fast and Slow. Farrar, Straus and Giroux.")
    exp["c6"] = "UNVERIFIABLE"
    text = " ".join(sents) + "\n\nReferences\n" + "\n".join(refs)
    (ROOT / "static/sample/essay.json").write_text(json.dumps({"title": "Sample essay (real papers)", "mode": "essay", "text": text,
                                                              "expected": exp, "seeded": False}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote static/sample/essay.json from real items (the book may resolve as NOT_FOUND or no_abstract: both are fine)")


def build_cases() -> None:
    items = [json.loads(l) for l in OUT.read_text(encoding="utf-8").splitlines() if l.strip()]
    reals = [i for i in items if i["group"] == "REAL"][:6]
    fabs = [i for i in items if i["group"] == "FABRICATED"][:2]
    mis = [i for i in items if i.get("mismatch_kind") == "same_topic"][:1]
    pool = reals + fabs + mis
    sents, refs = [], []
    for n, i in enumerate(pool[:9], 1):
        sents.append(f"{i['claim'].rstrip('.')} [{n}].")
        refs.append(f"[{n}] {i['ref_string']}")
    # wrong-year reference, typo DOI, book, non-ASCII authors (hand-assembled variants of real items)
    wy = dict(reals[0]); typo = dict(reals[1])
    refs[0] = re.sub(r"\((\d{4})\)", lambda m: f"({int(m.group(1)) + 2})", refs[0], count=1)
    if reals[1]["ref"]["doi"]:
        d = reals[1]["ref"]["doi"]
        refs[1] = refs[1].replace(d, d[:-1] + ("0" if d[-1] != "0" else "1"))
    sents.append("Intuitive judgement is fast but error-prone [10].")
    refs.append("[10] Kahneman, D. (2011). Thinking, Fast and Slow. Farrar, Straus and Giroux.")
    sents.append("Two studies agree on this finding [1, 2].")
    sents.append("Names with accents must survive parsing [11].")
    refs.append("[11] Müller, K., & Zhāng, W. (2019). " + reals[2]["ref"]["title"] + ". " + (reals[2]["ref"].get("venue") or "") + ".")
    (ROOT / "eval/cases/case4.txt").write_text(" ".join(sents) + "\n\nReferences\n" + "\n".join(refs) + "\n", encoding="utf-8")
    print("wrote eval/cases/case4.txt (UNTESTED against live APIs; check it parses to 12 citations before relying on it)")


async def main_async(a) -> None:
    if settings.is_demo:
        raise SystemExit("DEMO-SEED mode: building the reference set needs live network and GEMINI_API_KEY. "
                         "Refusing to fabricate a 'real' dataset. The synthetic demo fixtures live in eval/build_seed.py.")
    cache.init_cache()
    if a.sample:
        build_sample()
    elif a.cases:
        build_cases()
    elif a.apply_spotcheck:
        await apply_spotcheck()
    else:
        await stage1()


def main() -> None:
    ap = argparse.ArgumentParser(description="Build eval/dataset.jsonl (needs network + Gemini key)")
    ap.add_argument("--apply-spotcheck", action="store_true")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--cases", action="store_true")
    asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    main()
