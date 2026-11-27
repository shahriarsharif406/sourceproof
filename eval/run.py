"""`python -m eval.run [--config full|lite|llm_only|all] [--limit N] [--no-llm-cache] [--sweep] [--dataset PATH]`

Calls pipeline.verify_one directly (no HTTP). In DEMO-SEED mode only config `full` can run, on the tiny
synthetic demo dataset, and output goes to eval/results_demo.* labelled "not an evaluation".
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from app import cache, judge as judge_mod, llm, parse as parse_mod, pipeline
from app.config import settings
from app.context import RunContext, set_ctx
from eval import metrics

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "eval" / "dataset.jsonl"
DEMO_DATASET = ROOT / "eval" / "dataset_demo.jsonl"
LLM_ONLY_SYSTEM = ("Does this reference exist, and does it support the claim? Answer SUPPORTED / NOT_SUPPORTED / NOT_FOUND "
                   "with confidence. Put a one-line explanation in reason and leave evidence_quote empty.")
LLM_ONLY_SCHEMA = {"type": "OBJECT", "properties": {
    "label": {"type": "STRING", "enum": ["SUPPORTED", "NOT_SUPPORTED", "NOT_FOUND"]},
    "evidence_quote": {"type": "STRING"}, "reason": {"type": "STRING"}, "confidence": {"type": "NUMBER"}},
    "required": ["label", "evidence_quote", "reason", "confidence"]}


def load(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


async def _llm_only(item: dict, use_cache: bool) -> dict:
    set_ctx(RunContext(use_cache=use_cache))
    key = [settings.judge_model_key, "llmonly-v1", item["claim"], item["ref_string"]]
    hit = cache.get("judge", key)
    if hit:
        return hit
    raw = await llm.generate(LLM_ONLY_SYSTEM, f"CLAIM:\n{item['claim']}\n\nREFERENCE:\n{item['ref_string']}", LLM_ONLY_SCHEMA)
    j = json.loads(raw)
    cache.set("judge", key, j)
    return j


async def run_items(items: list[dict], config: str, use_cache: bool = True) -> list[dict]:
    sem = asyncio.Semaphore(3)
    model_override = settings.GEMINI_MODEL_LITE if config == "lite" else None

    async def one(it: dict) -> dict:
        async with sem:
            t0 = time.perf_counter()
            rec = {"id": it["id"], "gold": it["gold"], "group": it.get("group"), "topic": it.get("topic"),
                   "mismatch_kind": it.get("mismatch_kind")}
            if config == "llm_only":
                try:
                    j = await _llm_only(it, use_cache)
                    rec.update(pred=j["label"], reason_code="ok", confidence=round(float(j["confidence"]), 2))
                except (llm.LLMError, KeyError, ValueError) as e:
                    rec.update(pred="UNVERIFIABLE", reason_code="llm_unavailable", confidence=None, error=str(e)[:120])
            else:
                c = parse_mod.build_citation(1, it["claim"], it["ref_string"])
                r = await pipeline.verify_one(c, None, use_cache, "eval", model_override=model_override)
                rec.update(pred=r.verdict.value, reason_code=r.reason_code.value, confidence=r.confidence,
                           _judgement=r.judgement, _abstract=r.abstract, _live=r.cached is False)
            rec["ms"] = int((time.perf_counter() - t0) * 1000)
            return rec

    return await asyncio.gather(*(one(i) for i in items))


def sweep(recs: list[dict]) -> list[dict]:
    out = []
    for ts in (0.5, 0.6, 0.7, 0.8):
        for tn in (0.4, 0.5, 0.6, 0.7):
            items = []
            for r in recs:
                pred = r["pred"]
                if r.get("_judgement") is not None and r.get("_abstract"):
                    pred = judge_mod.calibrate(r["_judgement"], r["_abstract"], t_sup=ts, t_not=tn).verdict.value
                items.append({"gold": r["gold"], "pred": pred})
            m = metrics.compute(items)
            out.append({"T_SUP": ts, "T_NOT": tn, "accuracy": m["accuracy"], "selective_accuracy": m["selective_accuracy"],
                        "abstention_rate": m["abstention_rate"]})
    return out


def trust_paragraph(m: dict, items: list[dict]) -> str:
    nf = sum(1 for i in items if i["gold"] == "NOT_FOUND")
    caught = sum(1 for i in items if i["gold"] == "NOT_FOUND" and i["pred"] == "NOT_FOUND")
    real = sum(1 for i in items if i.get("group") == "REAL")
    same = [i for i in items if i.get("mismatch_kind") == "same_topic"]
    same_ok = sum(1 for i in same if i["pred"] == "NOT_SUPPORTED")
    return (f"On our {m['n']}-item reference set, SourceProof gave a definite answer for **{m['coverage'] * 100:.0f}%** of citations "
            f"and was right **{m['selective_accuracy'] * 100:.0f}%** of the time when it answered (overall {m['accuracy'] * 100:.0f}%, "
            f"abstained {m['abstention_rate'] * 100:.0f}%). It caught **{caught}/{nf}** fabricated references and called "
            f"**{m['false_alarm_count']}/{real}** real ones \"not found\". Same-topic mismatches caught: {same_ok}/{len(same)}. "
            "Thresholds were tuned on this same set, so expect slightly lower accuracy on new essays.")


async def run_config(config: str, limit: int | None = None, dataset: Path | None = None, use_cache: bool = True,
                     do_sweep: bool = False) -> dict:
    ds = dataset or (DEMO_DATASET if settings.is_demo else DATASET)
    items = load(ds)[: limit or None]
    if settings.is_demo and config != "full":
        return {"skipped": f"config '{config}' needs live Gemini; DEMO-SEED mode cannot run it"}
    recs = await run_items(items, config, use_cache)
    m = metrics.compute([{k: r[k] for k in ("gold", "pred", "group", "mismatch_kind")} for r in recs],
                        [r["ms"] for r in recs], llm_calls=sum(1 for r in recs if r.get("_live")))
    out = {"config": config, "model": ("demo-seed (recorded)" if settings.is_demo else
           (settings.GEMINI_MODEL_LITE if config == "lite" else settings.GEMINI_MODEL)), **m,
           "items": [{k: v for k, v in r.items() if not k.startswith("_")} for r in recs]}
    if do_sweep:
        out["threshold_sweep"] = sweep(recs)
    out["_recs"] = recs
    return out


def render_md(res: dict, ds_name: str, demo: bool) -> str:
    L = ["# Evaluation results", ""]
    if demo:
        L += ["> **DEMO-SEED RUN, NOT AN EVALUATION.** These numbers come from a tiny synthetic fixture set and "
              "recorded (seeded) judgements. They only prove the eval scripts run end to end. They say nothing about "
              "real-world accuracy. Run `python -m eval.build_dataset` and `python -m eval.run --config all` with API "
              "keys to produce real results.", ""]
    L += [f"Dataset: `{ds_name}`, generated {res['generated_at']}", ""]
    L += ["| config | model | n | accuracy | selective acc. | abstention | lenient acc. | false alarm | p50 ms | p95 ms |", "|---|---|---|---|---|---|---|---|---|---|"]
    for name, c in res["configs"].items():
        if "skipped" in c:
            L.append(f"| {name} | - | - | not run: {c['skipped']} | | | | | | |")
            continue
        L.append(f"| {name} | {c['model']} | {c['n']} | {c['accuracy']} | {c['selective_accuracy']} | {c['abstention_rate']} | "
                 f"{c['lenient_accuracy']} | {c['false_alarm_rate']} | {c['latency_ms']['p50']} | {c['latency_ms']['p95']} |")
    full = res["configs"].get("full")
    if full and "confusion" in full:
        L += ["", "## Confusion matrix (full)", "", metrics.confusion_markdown(full["confusion"]), "",
              "## Per class (full)", "", "| class | precision | recall | F1 | support |", "|---|---|---|---|---|"]
        for k, v in full["per_class"].items():
            L.append(f"| {k} | {v['precision']} | {v['recall']} | {v['f1']} | {v['support']} |")
    if res.get("repeat"):
        L += ["", f"Repeat consistency: cached agreement {res['repeat']['agreement_cached']}, uncached agreement {res['repeat'].get('agreement_uncached')}"]
    if not demo and full:
        L += ["", "## When results can and cannot be trusted", "", res.get("trust_paragraph", "")]
        errs = [i for i in full["items"] if i["gold"] != i["pred"]][:5]
        L += ["", "## First errors", ""] + [f"- `{i['id']}`: gold {i['gold']}, predicted {i['pred']} ({i['reason_code']})" for i in errs]
    sw = res.get("threshold_sweep")
    if sw:
        ok = [s for s in sw if s["abstention_rate"] <= 0.20] or sw
        best = max(ok, key=lambda s: s["selective_accuracy"])
        L += ["", f"Threshold sweep best (abstention <= 20%): T_SUP={best['T_SUP']}, T_NOT={best['T_NOT']}, selective accuracy {best['selective_accuracy']}. "
              "Tuned on the same items, so optimistic; the untuned 0.70/0.60 result is the headline."]
    return "\n".join(L) + "\n"


async def main_async(args) -> dict:
    cache.init_cache()
    demo = settings.is_demo
    ds = Path(args.dataset) if args.dataset else (DEMO_DATASET if demo else DATASET)
    if not ds.exists():
        raise SystemExit(f"Dataset {ds} not found. Build it with `python -m eval.build_dataset` (needs network + API keys).")
    configs = ["full", "lite", "llm_only"] if args.config == "all" else [args.config]
    res = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "mode": settings.data_mode,
           "dataset": ds.name, "dataset_sha": hashlib.sha256(ds.read_bytes()).hexdigest()[:16], "configs": {}}
    first = None
    for cfg in configs:
        out = await run_config(cfg, args.limit, ds, not args.no_llm_cache, do_sweep=args.sweep and cfg == "full")
        recs = out.pop("_recs", None)
        res["configs"][cfg] = out
        if cfg == "full" and recs:
            first = recs
            if args.sweep:
                res["threshold_sweep"] = out.get("threshold_sweep")
            res["trust_paragraph"] = trust_paragraph(out, out["items"])
    if first:
        again = await run_items(load(ds)[: args.limit or None], "full", True)
        res["repeat"] = {"agreement_cached": round(sum(a["pred"] == b["pred"] and a["confidence"] == b["confidence"] for a, b in zip(first, again)) / len(first), 4)}
        if not demo:
            raw = await run_items(load(ds)[: args.limit or None], "full", False)
            res["repeat"]["agreement_uncached"] = round(sum(a["pred"] == b["pred"] for a, b in zip(first, raw)) / len(first), 4)
        else:
            res["repeat"]["agreement_uncached"] = None
            res["repeat"]["note"] = "uncached rerun needs live Gemini; skipped in DEMO-SEED mode"
    suffix = "_demo" if demo else ""
    (ROOT / "eval" / f"results{suffix}.json").write_text(json.dumps(res, indent=2) + "\n")
    (ROOT / "eval" / f"results{suffix}.md").write_text(render_md(res, ds.name, demo))
    print(f"wrote eval/results{suffix}.json and .md ({settings.data_mode} mode)")
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description="SourceProof evaluation runner")
    ap.add_argument("--config", default="full", choices=["full", "lite", "llm_only", "all"])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--no-llm-cache", action="store_true")
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("--dataset")
    asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    main()
