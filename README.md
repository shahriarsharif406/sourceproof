# SourceProof

Paste an essay (or claim + reference pairs). For every citation SourceProof checks the paper exists (Crossref, then OpenAlex, then Semantic Scholar), fetches its abstract, and asks an LLM whether the abstract supports your sentence.
It must quote a sentence from the abstract as evidence, and it says "can't verify" instead of guessing; results are cached so reruns are identical.
Free, no sign-up, nothing stored except a public-metadata cache. It reads abstracts, not full papers.

> **Two modes, always labelled in the UI.**
> **DEMO-SEED** (default when `GEMINI_API_KEY` is empty): no network calls at all. Results come from a committed seed cache of **invented fixture papers** (DOI prefix `10.5555`, journal "SourceProof Demo Journal") plus recorded judgements. This is **seeded demo data, not live**. Only the built-in sample essay and the demo cases are covered; anything else answers "not in the seeded demo data".
> **LIVE** (when `GEMINI_API_KEY` is set): real Crossref/OpenAlex/Semantic Scholar lookups and real Gemini judgements. The built-in sample still cites the invented fixtures (labelled "seeded"); run `python -m eval.build_dataset` then `--sample` to swap in real papers.

## Run

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env          # optional; leave the key empty for DEMO-SEED mode
uvicorn app.main:app --port 8000
# open http://localhost:8000  ->  "Load sample essay"  ->  "Check citations"
python -m pytest -q           # 60 tests, all external hosts mocked (respx), no network needed
```
Python 3.11+ (developed and tested on 3.13). No frontend build step. Three.js r170 and the fonts are vendored under `static/`.

## Environment variables

| Var | Default | Notes |
|---|---|---|
| `GEMINI_API_KEY` | empty | empty => DEMO-SEED mode. Never sent to the browser, never logged. |
| `GEMINI_MODEL` | `gemini-3.8-flash` | judge + parse model. |
| `GEMINI_MODEL_LITE` | `gemini-3.5-flash-lite` | cheaper model for the A1 `lite` eval config (`GEMINI_MODEL_ALT` also accepted). |
| `LLM_RPM` | `8` | client-side throttle (free tier). |
| `OPENALEX_API_KEY`, `CONTACT_EMAIL`, `S2_API_KEY` | empty | recommended / optional; `CONTACT_EMAIL` goes in the Crossref User-Agent and OpenAlex `mailto`. |
| `CACHE_PATH`, `CACHE_SEED_PATH` | `data/cache.sqlite`, `data/cache_seed.sqlite` | seed is copied to the cache path on first start. |
| `DEMO_SEED` | `auto` | `auto` = demo when no key, `1` force demo, `0` force live. |
| `ENABLE_FAULTS` | `0` | `1` enables fault injection (`?faults=` / `X-SP-Fault`) and a "Simulated fault" selector in the UI. Demo deploy only. |

**Model IDs must be confirmed in Google AI Studio.** The defaults reflect what was reported for the free tier at build time (Gemini 2.5 models were reported shut down on 2026-10-16); they were not verified against the live API from this build environment. If an ID is rejected the app does not crash and does not silently swap models: each affected citation becomes "Can't verify" with a message naming the rejected ID and telling you to set `GEMINI_MODEL`. The existence check still works.

## Fault injection (R3)

With `ENABLE_FAULTS=1`: `?faults=crossref_429,llm_malformed@c2,all_sources_down:all,no_abstract@c1`. `name` = first citation only, `name:all` = every citation, `name@cN` = one citation. Injected rows carry a trace entry `injected_fault` and show a "Simulated fault (demo)" badge. Faults are never cached. `python -m eval.cases` runs F1a/F1b/F2/F3 and writes the result table (`eval/cases_demo.md` in demo mode).

## Honest limitations

- Reads abstracts only. A claim supported in the paper body but not the abstract shows as Partial or Can't verify.
- "Not found" is not proof a reference is fake: books, reports and web pages are often missing from scholarly indexes.
- It does not judge source quality, and the LLM can be wrong; the quoted evidence and the compare panel exist so you can check.
- **No live run happened in this build.** The sandbox had no network and no API keys. LIVE mode is covered only by unit tests with mocked hosts (`tests/`), not by a real call to Crossref, OpenAlex, Semantic Scholar or Gemini. Expect first-contact surprises (response shapes, model IDs, rate limits).
- **No real accuracy numbers exist yet.** `eval/results_demo.*` come from 11 synthetic fixtures and recorded judgements; they only prove the eval scripts run. The 60-item reference set (`eval/dataset.jsonl`), the human spot-check (`eval/spotcheck.csv`), the A1 model comparison and the threshold sweep need `python -m eval.build_dataset` and `python -m eval.run --config all --sweep` with network and keys. Thresholds are the untuned spec defaults (0.70 / 0.60 / 0.50).
- Case 4 (12-citation demanding essay) is not generated in demo mode (`python -m eval.build_dataset --cases` writes it; its parse result is untested against real data).
- 3D performance (>= 50 fps) was not measured; screenshots were taken with software WebGL (SwiftShader). Lighthouse was not run; axe-core reported 0 violations (WCAG 2 A/AA + best practice) on the empty, results and compare states.
- Fonts: Fraunces is the static "wght" subset (no SOFT/opsz axes), IBM Plex Sans 400/500/600; both self-hosted (OFL). The Partial icon is an approximation sign (`≈`) rather than the half circle in DESIGN.md because the half circle glyph is missing from common fallback fonts.

## Deploy

Render free tier only (`render.yaml`; no Cloudflare). Set `GEMINI_API_KEY`, `OPENALEX_API_KEY`, `CONTACT_EMAIL` in the dashboard. Free instances sleep: hit `/api/health` before a demo. Render's disk is ephemeral; the committed `data/cache_seed.sqlite` is copied in at start.

## Deviations from SPEC.md

Defaults for model IDs (see above); extra optional response fields `seeded`, `why`, `judgement` on a result and `data_mode` on the summary; `app/context.py` (per-citation trace/fault context); `/api/health` also returns `mode`; extra `eval/build_seed.py`, `eval/seed_world.py`, `eval/dataset_demo.jsonl`, `eval/cases/`; the Partial icon; `tests/test_http.py` and `tests/test_build_dataset.py`. With `crossref_429:all` a citation that has no abstract in OpenAlex or Semantic Scholar becomes retryable "sources unavailable" (Crossref is the last abstract source and is down) instead of "no abstract": deliberate, because we cannot tell.

## Rubric-evidence map

| Evidence | Where |
|---|---|
| Pipeline, schemas, calibration (A2) | `docs/SPEC.md` section 5, `app/pipeline.py`, `app/judge.py` |
| Accuracy, confusion matrix, trust paragraph (A3), A1 comparison | `eval/results.md` / `eval/results.json` (NOT YET PRODUCED, see limitations); demo-only `eval/results_demo.md` |
| AI-assisted development log (A4) | `docs/AI_DEV_LOG.md`, `eval/spotcheck.csv` (NOT YET PRODUCED) |
| Four cases (R2) and failure handling (R3) | `eval/cases_demo.md`, `eval/cases.py`, `tests/test_pipeline_faults.py` |
| UI states (D1 to D4) | `docs/screens/*.png`, `static/` |
| Design and 3D scene | `docs/DESIGN.md`, `static/js/scene.js` |
