# Live evaluation, 28 Nov 2026

Run against the deployed app (https://sourceproof.onrender.com, commit 8370d03), real Crossref / OpenAlex / Semantic Scholar lookups, judge model **gemini-3.5-flash-lite** (the default `gemini-3.5-flash` hit its free-tier quota during testing), cache off, one citation per request.
Dataset: `eval/dataset.jsonl`, 60 items: 30 true claims, 20 wrong claims about real papers, 10 invented references.

**Ground truth is author-constructed** from the well-known abstracts of these papers. It has not been independently double-checked by a second person.

| Group | n | Correct verdict | Can't verify (no abstract) | Not found | Wrong verdict |
|---|---|---|---|---|---|
| True claims (expect SUPPORTED) | 30 | 22 | 6 | 2 | 0 |
| Wrong claims (expect NOT_SUPPORTED) | 20 | 16 | 3 | 1 | 0 |
| Invented references (expect NOT_FOUND) | 10 | 10 | 0 | 0 | 0 |

- No wrong claim was marked SUPPORTED or PARTIAL (0/20); no true claim was marked NOT_SUPPORTED (0/30).
- Whenever the paper was found and had an abstract (38 items), the verdict matched the label.
- 9 of 50 real-paper items got "can't verify" because Crossref, OpenAlex and Semantic Scholar had no abstract (Nature, Science and similar paywalled papers). That is the designed abstain behaviour, not a correct judgement, so it is counted separately.
- 3 real papers were reported "not found" (e.g. the original GAN paper): a recall gap of the title search, shown to the user as "not found, not proof it is fake".

## Bugs this evaluation found (all fixed in the repo)
1. `token_set_ratio` scored 100 when one title's words were a subset of another's, so a long title by other authors could match; now penalised by word-count ratio.
2. A same-title paper with a different first author was auto-accepted; now only offered as a candidate.
3. OpenAlex's record for the DDPM paper carried another paper's text as its abstract; abstracts whose opening shares fewer than half of the title's content words are now rejected and the next source is tried.

Small sample, one run, single judge model: treat these as a smoke test of behaviour, not a benchmark.
