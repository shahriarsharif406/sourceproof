"""Metrics per EVAL_PLAN section 3."""
from __future__ import annotations

from typing import Optional

PRED_LABELS = ["SUPPORTED", "PARTIAL", "NOT_SUPPORTED", "UNVERIFIABLE", "NOT_FOUND"]
GOLD_ORDER = ["SUPPORTED", "NOT_SUPPORTED", "NOT_FOUND", "UNVERIFIABLE"]


def _pct(xs: list[float], p: float) -> int:
    if not xs:
        return 0
    xs = sorted(xs)
    k = min(len(xs) - 1, max(0, int(round(p * (len(xs) - 1)))))
    return int(xs[k])


def _safe(a: float, b: float) -> float:
    return round(a / b, 4) if b else 0.0


def compute(items: list[dict], latencies_ms: Optional[list[float]] = None, llm_calls: Optional[int] = None) -> dict:
    """items: dicts with gold, pred, group (optional), mismatch_kind (optional)."""
    n = len(items)
    gold_labels = [g for g in GOLD_ORDER if any(i["gold"] == g for i in items)]
    norm_pred = lambda i: "SUPPORTED" if i["pred"] == "PARTIAL" else i["pred"]  # noqa: E731
    strict = sum(1 for i in items if i["pred"] == i["gold"])
    lenient = sum(1 for i in items if norm_pred(i) == i["gold"])
    abstained = sum(1 for i in items if i["pred"] == "UNVERIFIABLE")
    answered = n - abstained
    answered_correct = sum(1 for i in items if i["pred"] != "UNVERIFIABLE" and i["pred"] == i["gold"])
    per_class = {}
    for k in gold_labels:
        tp = sum(1 for i in items if i["gold"] == k and i["pred"] == k)
        pred_k = sum(1 for i in items if i["pred"] == k)
        gold_k = sum(1 for i in items if i["gold"] == k)
        p, r = _safe(tp, pred_k), _safe(tp, gold_k)
        per_class[k] = {"precision": p, "recall": r, "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0, "support": gold_k}
    matrix = [[sum(1 for i in items if i["gold"] == g and i["pred"] == p) for p in PRED_LABELS] for g in gold_labels]
    real = [i for i in items if i.get("group") == "REAL"]
    same = [i for i in items if i.get("mismatch_kind") == "same_topic"]
    out = {
        "n": n, "accuracy": _safe(strict, n), "selective_accuracy": _safe(answered_correct, answered),
        "coverage": _safe(answered, n), "abstention_rate": _safe(abstained, n), "lenient_accuracy": _safe(lenient, n),
        "false_alarm_rate": _safe(sum(1 for i in real if i["pred"] == "NOT_FOUND"), len(real)),
        "false_alarm_count": sum(1 for i in real if i["pred"] == "NOT_FOUND"),
        "fabrication_catch_rate": per_class.get("NOT_FOUND", {}).get("recall"),
        "same_topic_recall": _safe(sum(1 for i in same if i["pred"] == "NOT_SUPPORTED"), len(same)) if same else None,
        "per_class": per_class,
        "confusion": {"labels_gold": gold_labels, "labels_pred": PRED_LABELS, "matrix": matrix},
    }
    if latencies_ms is not None:
        out["latency_ms"] = {"p50": _pct(latencies_ms, 0.5), "p95": _pct(latencies_ms, 0.95)}
    if llm_calls is not None and n:
        out["llm_calls_per_citation"] = round(llm_calls / n, 2)
    return out


def confusion_markdown(conf: dict) -> str:
    head = "| gold \\ pred | " + " | ".join(conf["labels_pred"]) + " |"
    sep = "|---|" + "---|" * len(conf["labels_pred"])
    rows = [f"| **{g}** | " + " | ".join(str(x) for x in r) + " |" for g, r in zip(conf["labels_gold"], conf["matrix"])]
    return "\n".join([head, sep, *rows])
