# SourceProof — Evaluation Plan

Goal: real numbers for A1 (model/design comparison), A3 (accuracy vs a clear reference, when to trust), A4 (human-checked AI-assisted work), R2 (four cases), R3 (two failures with different causes). Everything is reproducible with `python -m eval.build_dataset`, `python -m eval.run`, `python -m eval.cases`; all API responses go through the sqlite cache so reruns are identical.

## 1. Reference set (60 items, `eval/dataset.jsonl`)

| Group | n | Gold label | How made |
|---|---|---|---|
| REAL | 30 | `SUPPORTED` | claim paraphrases the cited paper's own abstract |
| MISMATCH | 20 | `NOT_SUPPORTED` | a REAL claim paired with a *different* real paper's reference (15 cross-topic, 5 same-topic = harder) |
| FABRICATED | 10 | `NOT_FOUND` | plausible reference for a work that does not exist |

Line schema:
```json
{"id":"real-bio-03","group":"REAL","topic":"biology","gold":"SUPPORTED",
 "claim":"…","ref":{"doi":"10.xxxx/…","title":"…","authors":["Surname","…"],"year":2019,"venue":"…"},
 "ref_string":"Surname, A., & Other, B. (2019). Title. Venue. https://doi.org/10.xxxx/…",
 "source_paper_id":"W123…","claim_paper_id":"W123…","with_doi":true,
 "claim_origin":"llm_draft|human_edited","spotcheck":"keep|change|reject"}
```
`with_doi`: for REAL and MISMATCH, half the items (alternate) omit the DOI from `ref_string` so the bibliographic-search path is tested, not just DOI lookup.

## 2. Building it (`eval/build_dataset.py`, < 1 h incl. spot-check)

1. **Source real records from OpenAlex** (one request per topic, cached):
   `GET https://api.openalex.org/works?filter=concepts.id:<C>,has_abstract:true,type:article,has_doi:true,publication_year:2012-2023,cited_by_count:>100,language:en&sort=cited_by_count:desc&per-page=25&select=id,doi,title,authorships,publication_year,primary_location,abstract_inverted_index&api_key=…`
   Topics (use `search=` text instead of concept id if concept filter fails): biology `"gut microbiome"`, education `"formative assessment"`, climate `"sea level rise"`, CS `"neural machine translation"`, psychology `"sleep deprivation memory"`, plus health `"physical activity depression"` as reserve. Take the first 6 per topic (5 topics → 30) whose rebuilt abstract is 600–2500 chars and has no "erratum/correction/retraction" in the title.
2. **Verify on Crossref** each DOI (`/works/{doi}`) → must return 200; record Crossref title/authors/year into `ref`. Drop and replace any failure.
3. **Draft claims with Gemini** (`GEMINI_MODEL`, temperature 0, prompt `claimdraft-v1`):
   > Write ONE sentence (15–30 words) a university student would write in an essay citing this paper. Paraphrase the main finding stated in the abstract; do not copy more than 5 consecutive words; do not add numbers or facts not in the abstract; no citation in the sentence. Return JSON {"claim": "..."}.
4. **Human spot-check (A4)**: script writes `eval/spotcheck.csv` (`id,abstract_first_300,claim,decision,edited_claim,note`). The owner reads every row (≈ 30 × 30 s = 15 min) and fills `decision` ∈ keep/change/reject. `change` → `edited_claim` replaces claim (`claim_origin=human_edited`); `reject` → script pulls the next record from that topic and re-drafts. `python -m eval.build_dataset --apply-spotcheck` merges it. Report counts (e.g. "27 keep / 2 change / 1 reject") in results.md and AI_DEV_LOG.md.
5. **MISMATCH**: deterministic with `random.Random(42)`. For 15 items: claim from topic *t*, reference from a paper of topic *(t+2) mod 5*. For 5 items: claim and reference from different papers in the *same* topic (demanding). Never reuse the claim's own paper.
6. **FABRICATED** (10): generate from templates with seeded RNG: title = `"{Adjective} {topic noun phrase} and {outcome}: a {study type} of {population}"`, 3 common surnames, year 2016–2022, venue = a real journal in that topic (makes it plausible). 5 items without DOI; 5 with a DOI using the real prefix of that journal's publisher and a random suffix. **Validation**: run the app's `resolve()` on each; if any returns a match ≥ 0.80 or the DOI resolves (Crossref 200), regenerate. Record that check in the line (`"validated_absent":true`).
7. **Sample essay** (`--sample`): build `static/sample/essay.json` from 3 REAL (different topics), 1 MISMATCH, 1 FABRICATED, plus 1 real book (`Kahneman, D. (2011). Thinking, Fast and Slow.` — expected NOT_FOUND or UNVERIFIABLE/no_abstract; both demonstrate the honesty caveat) written as a flowing APA-style paragraph with a References section. Store the expected verdicts.

## 3. Metrics (`eval/metrics.py`)

Predicted labels: SUPPORTED, PARTIAL, NOT_SUPPORTED, UNVERIFIABLE, NOT_FOUND. Gold: SUPPORTED, NOT_SUPPORTED, NOT_FOUND.
- **Abstain** = UNVERIFIABLE. Abstention rate = abstained / total.
- **Strict** correctness: pred == gold. **Lenient**: PARTIAL counts as SUPPORTED. Report both; headline = strict.
- Per gold class *k* (on all items, abstentions count as misses): precision_k = TP / predicted-as-k, recall_k = TP / gold-k, F1.
- Overall accuracy = correct / 60. **Selective accuracy** = correct / non-abstained. Coverage = 1 − abstention.
- Confusion matrix: rows gold (3) × columns pred (5).
- Fabrication catch rate = recall(NOT_FOUND). **False-alarm rate** = REAL items predicted NOT_FOUND / 30 (the number students most care about: "it called my real source fake").
- Latency p50/p95 per citation (cold cache), LLM calls per citation.

`results.json`:
```json
{"generated_at":"…","dataset_sha":"…","configs":{
  "full":{"model":"…","n":60,"accuracy":0.0,"selective_accuracy":0.0,"abstention_rate":0.0,
          "lenient_accuracy":0.0,"false_alarm_rate":0.0,
          "per_class":{"SUPPORTED":{"precision":0,"recall":0,"f1":0,"support":30},"NOT_SUPPORTED":{…},"NOT_FOUND":{…}},
          "confusion":{"labels_gold":[…],"labels_pred":[…],"matrix":[[…]]},
          "latency_ms":{"p50":0,"p95":0},"items":[{"id":"…","gold":"…","pred":"…","reason_code":"…","confidence":0.0}]},
  "lite":{…},"llm_only":{…}},
 "repeat":{"agreement_cached":1.0,"agreement_uncached":0.0},
 "threshold_sweep":[{"T_SUP":0.6,"T_NOT":0.5,"accuracy":0,"abstention_rate":0}, …]}
```
`results.md`: one comparison table across configs, the confusion matrix for `full` as a Markdown table, the trust paragraph (§6), spot-check counts, and the 5 worst errors with one-line explanations.

## 4. Runs (`eval/run.py`)

CLI: `python -m eval.run [--config full|lite|llm_only|all] [--limit N] [--no-llm-cache] [--sweep]`. Calls `pipeline.verify_one` directly (no HTTP). Respects `LLM_RPM` (60 items × ~1 LLM call ≈ 8 min cold on free tier; cached afterwards).

### 4.1 A1 baseline comparison (three configs)
| Config | Existence check | Judge model | Purpose |
|---|---|---|---|
| `full` | Crossref→OpenAlex→S2 first | `GEMINI_MODEL` (Flash) | the shipped design |
| `lite` | same | `GEMINI_MODEL_ALT` (Flash-Lite) | cheaper/faster model: does quality drop? |
| `llm_only` | none | `GEMINI_MODEL` | prompt: "Does this reference exist, and does it support the claim? Answer SUPPORTED / NOT_SUPPORTED / NOT_FOUND with confidence." — shows why existence-first matters |
Expected story (verify, don't assume): `llm_only` misses fabricated references (low NOT_FOUND recall) because the model "recognises" plausible titles; `lite` is close to `full` on SUPPORTED but weaker on same-topic mismatches. Write whatever the numbers show; choose the shipped model from these numbers and state it in Devpost.

### 4.2 Repeat consistency
Run `full` twice with cache (expect agreement 1.0, and report it) and once with `--no-llm-cache` (raw LLM at temperature 0; report % identical labels vs the first run). Both go into `repeat`.

### 4.3 Threshold sweep (`--sweep`, uses cached judgements, no new calls)
Grid T_SUP ∈ {0.5,0.6,0.7,0.8}, T_NOT ∈ {0.4,0.5,0.6,0.7}. Pick the pair maximising selective accuracy subject to abstention ≤ 20%; write chosen values into `app/config.py` defaults and note it in results.md. Caveat in writeup: thresholds tuned on the same 60 items, so numbers are optimistic; report the untuned (0.70/0.60) result alongside.

## 5. R2 case table (`eval/cases.py` → `eval/cases.md`; these are also the demo shots)

| Case | Input | What differs | Expected | Evidence to capture |
|---|---|---|---|---|
| 1 Ordinary | `/api/sample` essay (6 cites, APA, mixed DOI/no-DOI, References section) | essay mode, auto-extract | per `expected` in essay.json | screenshot of completion + compare panel |
| 2 Ordinary, different inputs | claim+reference list mode, 5 lines, psychology/education, IEEE-quoted titles, no DOIs, one PARTIAL-style overstated claim (human-written: take a REAL claim and add "proves that all…") | pairs mode, search path, PARTIAL | 3 SUPPORTED, 1 PARTIAL (or SUPPORTED with lower confidence — record actual), 1 NOT_SUPPORTED | row list screenshot |
| 3 Repeat | Case 1 again | cache | identical verdicts and confidences, `cache_hits == total`, elapsed < 3 s | side-by-side summaries with `input_hash` and timings |
| 4 Demanding | 12-citation essay: numeric `[n]` cites, 2 sentences citing two sources each, one wrong-year reference, one DOI with a typo (one character changed), 2 fabricated, 1 book, 1 same-topic mismatch, 1 reference with non-ASCII author names (e.g. "Müller", "Zhāng") | volume, messy formats | typo-DOI still resolved via title search; book → NOT_FOUND with caveat; all 12 returned, no request error | full results + elapsed + per-verdict counts |

`cases.py` writes for each case: input file path (`eval/cases/case{1..4}.txt`), expected, actual, pass/fail, elapsed_ms, cache_hits.

## 6. R3 failure injection (deterministic; uses SPEC §8 faults)

| Test | How | Cause | Expected handling | Pass condition |
|---|---|---|---|---|
| F1a source rate-limit | Case 1 with `?faults=crossref_429:all` | external API 429 | 3 attempts on Crossref with backoff, then OpenAlex fallback | all verdicts equal Case 1 baseline; traces show `retry`×3 + `fallback` |
| F1b all sources down mid-run | Case 1 with `?faults=all_sources_down@c4` | network outage | c4 → UNVERIFIABLE `sources_unavailable`, `retryable:true`; c1–c3, c5, c6 unchanged; then **Retry failed only** without fault → c4 resolves | earlier results byte-identical before/after; retry fixes c4 |
| F2 malformed LLM JSON | Case 2 with `?faults=llm_malformed@c2` | AI output invalid | one repair retry (still malformed by injection) → UNVERIFIABLE `llm_invalid_json` | no crash, other rows unaffected, reason text shown |
| F3 no abstract | Case 1 with `?faults=no_abstract@c1` (plus naturally the book) | missing data | UNVERIFIABLE `no_abstract` + paper link | `paper.url` present |

Fault targeting syntax is defined in SPEC §4/§8: `name`, `name:all`, or `name@cN`. For the video, show F1b and F2 (different causes: infrastructure vs AI output). Tests in `tests/test_pipeline_faults.py` mirror this table with respx mocks (no network).

## 7. "When results can and cannot be trusted" (fill from real numbers; template)

> On our 60-item reference set (30 real citations, 20 mismatched, 10 fabricated), SourceProof gave a definite answer for **{coverage}%** of citations and was right **{selective_accuracy}%** of the time when it answered (overall {accuracy}%, abstained {abstention}%). It caught **{nf_recall}/10** fabricated references and called **{false_alarm}/30** real ones "not found". **Trust it most** for journal articles with a DOI or exact title, and for clear mismatches between a claim and an unrelated paper. **Trust it less** for same-topic mismatches (recall {same_topic_recall}/5), claims that overstate a finding (often labelled PARTIAL), and anything only in books, reports or websites (not in scholarly indexes → NOT FOUND is not proof of fabrication). It reads abstracts only, so a claim supported in the paper body but not the abstract will show as Partial or Can't verify. Thresholds were tuned on this same set, so expect slightly lower accuracy on new essays.

Place this paragraph in results.md, Devpost "Testing" section, and (short form) the honesty strip.

## 8. A4 — AI-assisted development log (`docs/AI_DEV_LOG.md`)
Table maintained during the build: `date | AI tool (Claude Opus/Sonnet, Gemini) | what it produced | human check done | decision keep/change/reject | why`. Minimum entries: spec (Opus) → owner review; code modules (Sonnet) → tests run; drafted eval claims (Gemini) → spot-check counts; LLM judge prompt v1 → changes after reading 10 failures; one rejected AI suggestion (e.g. "let the LLM decide existence" — rejected after `llm_only` numbers).

## 9. Devpost description outline → evidence map

| Section | Rubric | Content | Cite file / artifact |
|---|---|---|---|
| The problem | V1 | Students and AI-written drafts include references that don't exist or don't say what's claimed. Cite published studies on fabricated references in ChatGPT output, e.g. Walters & Wilder 2023 (*Scientific Reports*), Bhattacharyya et al. 2023 (*Cureus*) — run their DOIs through SourceProof and quote their headline figures from the papers themselves. Realistic example: the sample essay. | `static/sample/essay.json`, screenshot |
| Existing tools | V2 | Comparison table: manual Google Scholar search, Crossref/DOI lookup alone, scite.ai, Elicit/Consensus (verify current pricing/features from their official pages and link them on the day of writing). SourceProof's difference: free, no sign-up, existence AND support check in one pass, shows the evidence sentence, abstains instead of guessing. User benefit: minutes per essay instead of opening every paper. | links in Devpost |
| Who can use it | V3 | Paste-whole-essay, no account, works on phone, honest caveats | live link, mobile screenshot |
| Why this AI | A1 | Gemini Flash vs Flash-Lite vs LLM-only table | `eval/results.md` §configs |
| Our AI design | A2 | Existence-first deterministic check; LLM only for parsing + support; strict JSON schema; grounded-quote rule; calibrated thresholds; abstain path | `docs/SPEC.md` §5, `app/judge.py` |
| How accurate | A3 | confusion matrix, per-class P/R, abstention, trust paragraph | `eval/results.json`, `eval/results.md` |
| Human-checked AI dev | A4 | spot-check counts + keep/change/reject log | `eval/spotcheck.csv`, `docs/AI_DEV_LOG.md` |
| It works end to end | R1 | sample essay → results → compare | video 0:20–1:20 |
| Four cases | R2 | case table | `eval/cases.md` |
| Failures handled | R3 | F1b + F2 demo, earlier work preserved, retry failed only | `eval/cases.md` §R3, `tests/test_pipeline_faults.py` |
| Clear key actions | D1 | single cyan primary action | screenshot |
| Consistent states | D2 | empty/progress/complete/error screenshots | 4 screenshots |
| Burden removed | D3 | paste whole essay; nearest real papers | video shot |
| Grouped + compared | D4 | grouped results; claim vs abstract with highlighted evidence | compare-panel screenshot |
| Limits | — | honesty strip text | — |

Video (2:45 target): 0:00 problem hook (fake citation example) · 0:15 scene + paste essay · 0:30 lens sweep · 0:50 completion + compare panel · 1:15 NOT FOUND + nearest papers · 1:30 Case 2 list mode · 1:45 fault demo F1b + F2 · 2:05 eval numbers + trust paragraph · 2:30 A1 table + close.
