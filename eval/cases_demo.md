# R2 cases and R3 failure injection

Mode: **demo_seed** (seeded demo data, not live: fixtures are invented papers; this proves the pipeline, not real-world accuracy)

## R2 case table

| Case | Expected | Actual | Pass | elapsed ms | cache hits |
| --- | --- | --- | --- | --- | --- |
| 1 Ordinary (essay) | {'c1': 'SUPPORTED', 'c2': 'SUPPORTED', 'c3': 'NOT_SUPPORTED', 'c4': 'NOT_FOUND', 'c5': 'UNVERIFIABLE', 'c6': 'SUPPORTED'} | {'c1': 'SUPPORTED', 'c2': 'SUPPORTED', 'c3': 'NOT_SUPPORTED', 'c4': 'NOT_FOUND', 'c5': 'UNVERIFIABLE', 'c6': 'SUPPORTED'} | PASS | 12 | 6/6 |
| 2 Ordinary, pairs mode | {'c1': 'SUPPORTED', 'c2': 'SUPPORTED', 'c3': 'SUPPORTED', 'c4': 'PARTIAL', 'c5': 'NOT_SUPPORTED'} | {'c1': 'SUPPORTED', 'c2': 'SUPPORTED', 'c3': 'SUPPORTED', 'c4': 'PARTIAL', 'c5': 'NOT_SUPPORTED'} | PASS | 7 | 5/5 |
| 3 Repeat of case 1 | identical verdicts+confidences, cache_hits == total, < 3 s | identical=True | PASS | 7 | 6/6 |
| 4 Demanding (12 cites) | see EVAL_PLAN 5 | NOT RUN: needs live data (`python -m eval.build_dataset --cases`) | NOT RUN | - | - |

Note: in DEMO-SEED mode every lookup is served from the committed seed, so even the 'first' run of case 1 is a cache read; a true cold-cache timing needs live mode.

## R3 failure injection

| Test | Fault | Observed | Pass |
| --- | --- | --- | --- |
| F1a source rate-limit | crossref_429:all | verdicts equal case 1: True; c1 crossref retries=3, fallback=True | PASS |
| F1b all sources down on c4 | all_sources_down@c4 | c4=UNVERIFIABLE/sources_unavailable retryable=True; other results unchanged=True; retry-failed-only restores c4=True (NOT_FOUND) | PASS |
| F2 malformed LLM JSON | llm_malformed@c2 | c2=UNVERIFIABLE/llm_invalid_json; others unaffected=True | PASS |
| F3 no abstract | no_abstract@c1 | c1=UNVERIFIABLE/no_abstract; paper.url=https://doi.org/10.5555/sp-demo.1001; book-like c5=no_abstract | PASS |

Overall: ALL PASS (7/7 checks run)
