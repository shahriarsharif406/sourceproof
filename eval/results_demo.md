# Evaluation results

> **DEMO-SEED RUN, NOT AN EVALUATION.** These numbers come from a tiny synthetic fixture set and recorded (seeded) judgements. They only prove the eval scripts run end to end. They say nothing about real-world accuracy. Run `python -m eval.build_dataset` and `python -m eval.run --config all` with API keys to produce real results.

Dataset: `dataset_demo.jsonl`, generated 2026-11-27T20:07:43+00:00

| config | model | n | accuracy | selective acc. | abstention | lenient acc. | false alarm | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| full | demo-seed (recorded) | 11 | 0.9091 | 0.9 | 0.0909 | 1.0 | 0.0 | 0 | 4 |

## Confusion matrix (full)

| gold \ pred | SUPPORTED | PARTIAL | NOT_SUPPORTED | UNVERIFIABLE | NOT_FOUND |
|---|---|---|---|---|---|
| **SUPPORTED** | 6 | 1 | 0 | 0 | 0 |
| **NOT_SUPPORTED** | 0 | 0 | 2 | 0 | 0 |
| **NOT_FOUND** | 0 | 0 | 0 | 0 | 1 |
| **UNVERIFIABLE** | 0 | 0 | 0 | 1 | 0 |

## Per class (full)

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| SUPPORTED | 1.0 | 0.8571 | 0.9231 | 7 |
| NOT_SUPPORTED | 1.0 | 1.0 | 1.0 | 2 |
| NOT_FOUND | 1.0 | 1.0 | 1.0 | 1 |
| UNVERIFIABLE | 1.0 | 1.0 | 1.0 | 1 |

Repeat consistency: cached agreement 1.0, uncached agreement None

Threshold sweep best (abstention <= 20%): T_SUP=0.5, T_NOT=0.4, selective accuracy 0.9. Tuned on the same items, so optimistic; the untuned 0.70/0.60 result is the headline.
