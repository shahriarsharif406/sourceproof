"""Build the committed DEMO-SEED cache (data/cache_seed.sqlite) + sample essay + demo cases.

    python -m eval.build_seed

Entirely offline and deterministic. Everything written is synthetic and flagged `_seeded`.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import sqlite3
from pathlib import Path

from app import cache, judge as judge_mod, parse as parse_mod
from app.config import DEMO_MODEL_KEY, settings
from app.match import match_score, norm
from eval import seed_world as W

ROOT = Path(__file__).resolve().parent.parent
SEED_TS = 1_700_000_000


def rec_crossref(p) -> dict:
    return {"source": "crossref", "doi": p["doi"], "title": p["title"], "authors": p["authors"], "year": p["year"],
            "venue": W.VENUE, "url": f"https://doi.org/{p['doi']}", "work_type": "journal-article", "abstract": None, "_seeded": True}


def rec_openalex(p) -> dict:
    d = rec_crossref(p)
    d.update(source="openalex", abstract=p["abstract"])
    return d


def abstract_sentences(a: str) -> list[str]:
    return re.split(r"(?<=[.!?])\s+", a)


def main() -> None:
    settings.CACHE_PATH = str(ROOT / "data" / "cache_seed.sqlite")
    for ext in ("", "-wal", "-shm"):
        try:
            os.remove(settings.CACHE_PATH + ext)
        except FileNotFoundError:
            pass
    settings.DEMO_SEED = "1"
    put = lambda ns, k, v: cache.set(ns, k, v, created_at=SEED_TS)  # noqa: E731

    for p in W.PAPERS.values():
        put("crossref_doi", p["doi"], rec_crossref(p))
        put("openalex_doi", p["doi"], rec_openalex(p))
        put("s2_doi", p["doi"], {"_none": True, "_seeded": True})
        if p["abstract"]:
            put("abstract", p["doi"], {"abstract": p["abstract"], "source": "openalex", "_seeded": True})

    # parse both demo inputs with the real parser so recorded keys match exactly
    sample = parse_mod.parse_essay(W.SAMPLE_TEXT)[0]
    sample_c = parse_mod.finalize(sample)
    case2_c = parse_mod.finalize(parse_mod.parse_pairs(W.CASE2_TEXT)[0])
    assert len(sample_c) == 6 and len(case2_c) == 5, (len(sample_c), len(case2_c))

    # title searches (no-DOI path): record the exact query each citation will use
    def seed_search(c, key):
        p = W.PAPERS[key]
        q = norm(parse_mod_query(c))
        items = [] if key == "fake" else [rec_crossref(p)]
        put("crossref_q", q, {"items": items, "_seeded": True})
        return q

    def parse_mod_query(c):
        return c.title or c.ref_raw

    for c, key in zip(sample_c, W.SAMPLE_PAPER_KEYS):
        if key == "fake":
            near = rec_crossref(W.PAPERS["near"])
            put("crossref_q", norm(parse_mod_query(c)), {"items": [near], "_seeded": True})
            sc = match_score(near, c.title, c.authors, c.year, c.ref_raw)
            assert 0.45 <= sc < 0.80, f"near-miss score {sc} outside candidate band"
        elif not c.doi:
            put("crossref_q", norm(parse_mod_query(c)), {"items": [rec_crossref(W.PAPERS[key])], "_seeded": True})
    for c, key in zip(case2_c, W.CASE2_PAPER_KEYS):
        put("crossref_q", norm(parse_mod_query(c)), {"items": [rec_crossref(W.PAPERS[key])], "_seeded": True})

    # mirror every recorded search on OpenAlex and Semantic Scholar so source fallbacks work offline
    con0 = sqlite3.connect(settings.CACHE_PATH)
    rows = con0.execute("SELECT key, value FROM kv WHERE ns='crossref_q'").fetchall()
    con0.close()
    mirrored = {}
    for c in sample_c + case2_c:
        q = norm(parse_mod_query(c))
        v = cache.get("crossref_q", q, respect_ctx=False)
        if v is None:
            continue
        for ns, src in (("openalex_q", "openalex"), ("s2_q", "semantic_scholar")):
            items = [dict(i, source=src) for i in v["items"]]
            put(ns, q, {"items": items, "_seeded": True})

    # recorded judgements
    for tag, cits, keys in (("sample", sample_c, W.SAMPLE_PAPER_KEYS), ("case2", case2_c, W.CASE2_PAPER_KEYS)):
        for c, key in zip(cits, keys):
            spec = W.RECORDED.get((tag, c.id))
            if not spec:
                continue
            label, qi, reason, conf = spec
            abstract = W.PAPERS[key]["abstract"]
            quote = abstract_sentences(abstract)[qi] if qi is not None else ""
            j = {"label": label, "evidence_quote": quote, "reason": reason, "confidence": conf, "_seeded": True}
            put("judge", [DEMO_MODEL_KEY, judge_mod.PROMPT_VERSION, c.sentence, hashlib.sha256(abstract.encode()).hexdigest()], j)

    # sample essay + cases
    out = {"title": "Sample: sleep, feedback and coasts essay (DEMO-SEED data)", "mode": "essay", "text": W.SAMPLE_TEXT,
           "expected": W.SAMPLE_EXPECTED, "seeded": True,
           "note": "Seeded demo data, not live: the cited papers are invented fixtures (DOI prefix 10.5555)."}
    (ROOT / "static/sample/essay.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (ROOT / "eval/cases").mkdir(exist_ok=True)
    (ROOT / "eval/cases/case1.txt").write_text(W.SAMPLE_TEXT + "\n", encoding="utf-8")
    (ROOT / "eval/cases/case2.txt").write_text(W.CASE2_TEXT + "\n", encoding="utf-8")
    (ROOT / "eval/cases/expected.json").write_text(json.dumps(
        {"case1": {"mode": "essay", "expected": W.SAMPLE_EXPECTED}, "case2": {"mode": "pairs", "expected": W.CASE2_EXPECTED},
         "seeded": True}, indent=2) + "\n", encoding="utf-8")

    # tiny demo dataset (NOT a real evaluation set)
    gold_map = {"SUPPORTED": "SUPPORTED", "PARTIAL": "SUPPORTED", "NOT_SUPPORTED": "NOT_SUPPORTED", "NOT_FOUND": "NOT_FOUND",
                "UNVERIFIABLE": "UNVERIFIABLE"}
    lines = []
    for tag, cits, exp in (("sample", sample_c, W.SAMPLE_EXPECTED), ("case2", case2_c, W.CASE2_EXPECTED)):
        for c in cits:
            lines.append({"id": f"demo-{tag}-{c.id}", "group": "DEMO", "gold": gold_map[exp[c.id]], "claim": c.sentence,
                          "ref_string": c.ref_raw, "ref": {"doi": c.doi, "title": c.title, "authors": c.authors, "year": c.year},
                          "claim_origin": "hand_written_demo_fixture", "seeded": True})
    (ROOT / "eval/dataset_demo.jsonl").write_text("\n".join(json.dumps(l, ensure_ascii=False) for l in lines) + "\n", encoding="utf-8")
    # checkpoint WAL into the main file so a single file is committed
    con = sqlite3.connect(settings.CACHE_PATH)
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.execute("PRAGMA journal_mode=DELETE")
    n = con.execute("SELECT COUNT(*) FROM kv").fetchone()[0]
    con.close()
    print(f"wrote {settings.CACHE_PATH} ({n} entries), sample essay, 2 cases, dataset_demo.jsonl ({len(lines)} items)")


if __name__ == "__main__":
    main()
