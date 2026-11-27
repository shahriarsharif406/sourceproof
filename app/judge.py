"""Support judgement: prompt, JSON validation + one repair retry, and the confidence rule."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Optional

from pydantic import ValidationError
from rapidfuzz import fuzz

from . import cache, faults, llm
from .config import settings
from .context import get_ctx
from .schemas import Judgement, ReasonCode, Verdict

PROMPT_VERSION = "judge-v1"
SYSTEM = (
    "You check whether a scientific abstract supports a student's claim. Use ONLY the abstract; ignore outside "
    "knowledge. SUPPORTED: the abstract states the claim's main finding. PARTIAL: the abstract supports part of "
    "the claim, or the claim overstates it (stronger certainty, broader population, causal vs correlational). "
    "NOT_SUPPORTED: the abstract is about something else or contradicts the claim. INSUFFICIENT: the abstract is "
    "too vague to decide. evidence_quote: copy ONE sentence from the abstract exactly, character for character, "
    "that best supports your label (\"\" if NOT_SUPPORTED because unrelated). reason: one plain sentence a "
    "16-year-old understands, max 25 words. confidence: 0-1, how sure you are."
)
SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "label": {"type": "STRING", "enum": ["SUPPORTED", "PARTIAL", "NOT_SUPPORTED", "INSUFFICIENT"]},
        "evidence_quote": {"type": "STRING"}, "reason": {"type": "STRING"}, "confidence": {"type": "NUMBER"},
    },
    "required": ["label", "evidence_quote", "reason", "confidence"],
}


def user_prompt(sentence: str, abstract: str) -> str:
    return f"CLAIM:\n{sentence}\n\nABSTRACT:\n{abstract}"


def _validate(raw: str) -> Judgement:
    data = json.loads(raw)
    if isinstance(data, dict) and isinstance(data.get("reason"), str):
        data["reason"] = data["reason"][:200]
    return Judgement.model_validate(data)


async def judge(sentence: str, abstract: str) -> Optional[Judgement]:
    """Returns Judgement, or None after one failed repair retry (F2). Raises llm.LLMUnavailable."""
    ctx = get_ctx()
    model = ctx.model_override or settings.judge_model_key
    key = [model, PROMPT_VERSION, sentence, hashlib.sha256(abstract.encode()).hexdigest()]
    if not faults.is_active("llm_malformed"):
        hit = cache.get("judge", key)
        if hit is not None:
            return Judgement(**{k: v for k, v in hit.items() if not k.startswith("_")})
    user = user_prompt(sentence, abstract)
    raw = await llm.generate(SYSTEM, user, SCHEMA, model=ctx.model_override)
    try:
        j = _validate(raw)
    except (json.JSONDecodeError, ValidationError) as e:
        repair = f"Your previous output was invalid: {str(e)[:300]}. Return only valid JSON matching the schema."
        raw2 = await llm.generate(SYSTEM, user, SCHEMA, model=ctx.model_override, extra_user_turn=repair, first_user=user)
        try:
            j = _validate(raw2)
        except (json.JSONDecodeError, ValidationError):
            return None
    cache.set("judge", key, j.model_dump())
    return j


# ------------------------------------------------------------------ calibration
def _ws(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def locate_quote(quote: str, abstract: str) -> Optional[tuple[int, int]]:
    q = _ws(quote)
    if len(q) < 10:
        return None
    i = abstract.find(q)
    if i >= 0:
        return (i, i + len(q))
    al = fuzz.partial_ratio_alignment(q, abstract)
    if al is not None and al.score >= 90:
        return (al.dest_start, al.dest_end)
    return None


@dataclass
class Calibrated:
    verdict: Verdict
    reason_code: ReasonCode
    reason: str
    confidence: Optional[float]
    evidence_quote: Optional[str]
    evidence_span: Optional[tuple[int, int]]
    why: str


def calibrate(j: Judgement, abstract: str, t_sup: Optional[float] = None, t_not: Optional[float] = None,
              t_part: Optional[float] = None) -> Calibrated:
    t_sup = settings.T_SUP if t_sup is None else t_sup
    t_not = settings.T_NOT if t_not is None else t_not
    t_part = settings.T_PART if t_part is None else t_part
    span = locate_quote(j.evidence_quote, abstract) if j.evidence_quote else None
    quote = abstract[span[0]:span[1]] if span else None
    pct = int(round(j.confidence * 100))
    mk = lambda v, rc, why, conf=True: Calibrated(  # noqa: E731
        v, rc, j.reason, round(j.confidence, 2) if conf else None, quote, span, why)

    if j.label == "INSUFFICIENT":
        return mk(Verdict.UNVERIFIABLE, ReasonCode.LOW_CONFIDENCE,
                  "The AI said the abstract is too vague to decide, so we abstained instead of guessing.")
    if j.label in ("SUPPORTED", "PARTIAL") and not span:
        c = mk(Verdict.UNVERIFIABLE, ReasonCode.EVIDENCE_NOT_IN_ABSTRACT,
               "The AI did not point to a sentence that really appears in the abstract, so we did not trust its answer.")
        c.reason = "The AI's evidence could not be found in the abstract, so we did not guess."
        return c
    if j.label == "SUPPORTED":
        if j.confidence < t_sup:
            return mk(Verdict.PARTIAL, ReasonCode.LOW_CONFIDENCE,
                      f"AI said supported at {pct}%, below our {int(t_sup * 100)}% bar, so it is shown as Partial.")
        return mk(Verdict.SUPPORTED, ReasonCode.OK, f"AI said supported at {pct}% and quoted a sentence found in the abstract.")
    if j.label == "NOT_SUPPORTED":
        if j.confidence < t_not:
            return mk(Verdict.UNVERIFIABLE, ReasonCode.LOW_CONFIDENCE,
                      f"AI said not supported at only {pct}%, below our {int(t_not * 100)}% bar, so we abstained.")
        return mk(Verdict.NOT_SUPPORTED, ReasonCode.OK, f"AI said the abstract does not support the claim at {pct}%.")
    # PARTIAL
    if j.confidence < t_part:
        return mk(Verdict.UNVERIFIABLE, ReasonCode.LOW_CONFIDENCE,
                  f"AI said partly supported at only {pct}%, below our {int(t_part * 100)}% bar, so we abstained.")
    return mk(Verdict.PARTIAL, ReasonCode.OK, f"AI said the abstract supports only part of the claim ({pct}% sure).")
