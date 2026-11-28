"""Exercises eval.build_dataset stage 1 / spot-check / sample / cases against mocked hosts (no network)."""
import csv
import json
import re

import httpx

from eval import build_dataset as bd
from tests.conftest import ABSTRACT, gemini_text

LONG = (ABSTRACT + " ") * 2  # > 600 chars


def oa_results(topic_q: str):
    res = []
    for i in range(10):
        slug = re.sub(r"\W", "", topic_q)[:6]
        res.append({"id": f"https://openalex.org/W{slug}{i}", "doi": f"https://doi.org/10.7777/{slug}.{i}", "title": f"{topic_q} paper {i}",
                    "authorships": [{"author": {"display_name": f"A. Auth{i}"}}], "publication_year": 2015,
                    "primary_location": {"source": {"display_name": "J. Test"}}, "type": "article",
                    "abstract_inverted_index": {w: [p for p, x in enumerate(LONG.split()) if x == w] for w in set(LONG.split())}})
    return {"results": res}


async def test_stage1_then_spotcheck_sample_cases(mock, tmp_path, monkeypatch):
    monkeypatch.setattr(bd, "OUT", tmp_path / "dataset.jsonl")
    monkeypatch.setattr(bd, "SPOT", tmp_path / "spot.csv")
    monkeypatch.setattr(bd, "POOL", tmp_path / "pool.json")
    mock.get(url__startswith="https://api.openalex.org/works", params={"search": "gut microbiome"}).mock(side_effect=lambda r: httpx.Response(200, json=oa_results("gut microbiome")))
    for q in ("formative assessment", "sea level rise", "neural machine translation", "sleep deprivation memory"):
        mock.get(url__startswith="https://api.openalex.org/works", params={"search": q}).mock(side_effect=lambda r, q=q: httpx.Response(200, json=oa_results(q)))

    def crossref(req):
        m = re.search(r"/works/(10\.7777/[^?]+)", str(req.url))
        if m:
            return httpx.Response(200, json={"message": {"DOI": m.group(1), "title": ["T " + m.group(1)], "author": [{"family": "Auth"}], "issued": {"date-parts": [[2015]]}}})
        if "/works/10." in str(req.url):
            return httpx.Response(404)  # unknown DOI
        return httpx.Response(200, json={"message": {"items": []}})  # searches: nothing
    mock.get(url__startswith="https://api.crossref.org/works").mock(side_effect=crossref)
    mock.get(url__startswith="https://api.openalex.org/works/doi:").respond(404)
    mock.get(url__startswith="https://api.semanticscholar.org").mock(side_effect=lambda r: httpx.Response(404) if "/DOI:" in str(r.url) else httpx.Response(200, json={"data": []}))
    mock.post(re.compile(r"https://generativelanguage\.googleapis\.com/.*")).mock(side_effect=lambda r: gemini_text(json.dumps({"claim": "A short intervention improved outcomes among adults in the study."})))
    mock.get(url__startswith="https://api.openalex.org/works").mock(side_effect=lambda r: httpx.Response(200, json={"results": []}))  # fallthrough: no hits

    await bd.stage1()
    items = [json.loads(l) for l in bd.OUT.read_text().splitlines()]
    assert len(items) == 60 and sum(i["group"] == "REAL" for i in items) == 30
    assert sum(i["group"] == "MISMATCH" for i in items) == 20 and sum(1 for i in items if i.get("mismatch_kind") == "same_topic") == 5
    assert all(i["validated_absent"] for i in items if i["group"] == "FABRICATED")
    assert all(i["ref_string"] for i in items)
    # half of REAL items omit the DOI from the ref string
    assert sum("doi.org" in i["ref_string"] for i in items if i["group"] == "REAL") == 15

    rows = list(csv.DictReader(bd.SPOT.open()))
    assert len(rows) == 30
    for r in rows:
        r["decision"] = "keep"
    rows[0]["decision"], rows[0]["edited_claim"] = "change", "Edited by a human reader."
    with bd.SPOT.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=rows[0].keys())
        w.writeheader(); w.writerows(rows)
    await bd.apply_spotcheck()
    items = [json.loads(l) for l in bd.OUT.read_text().splitlines()]
    first = next(i for i in items if i["id"] == rows[0]["id"])
    assert first["claim"] == "Edited by a human reader." and first["claim_origin"] == "human_edited"

    # sample + case4 writers (redirected to tmp so the committed demo files are untouched)
    (tmp_path / "static/sample").mkdir(parents=True)
    (tmp_path / "eval/cases").mkdir(parents=True)
    monkeypatch.setattr(bd, "ROOT", tmp_path)
    bd.build_sample()
    sample = json.loads((tmp_path / "static/sample/essay.json").read_text())
    from app import parse
    pairs, _, unlinked = parse.parse_essay(sample["text"])
    assert sample["seeded"] is False and len(sample["expected"]) == 6 and len(pairs) >= 5
    bd.build_cases()
    txt = (tmp_path / "eval/cases/case4.txt").read_text()
    assert "References" in txt and "Kahneman" in txt
