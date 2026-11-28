"""Gemini REST client: JSON-schema mode, RPM throttle, retries, clear model-ID errors."""
from __future__ import annotations

import asyncio
import time
from typing import Optional

import httpx

from . import faults
from .config import settings
from .context import get_ctx
from .schemas import StepTrace
from .http import _delay, get_client

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
_lock = asyncio.Lock()
_last_call = 0.0


class LLMError(Exception):
    pass


class LLMUnavailable(LLMError):
    """No key, demo-seed miss, or 429/5xx after retries. Retryable except demo/model errors."""
    def __init__(self, message: str, retryable: bool = True):
        super().__init__(message)
        self.retryable = retryable


class LLMModelRejected(LLMUnavailable):
    def __init__(self, model: str, detail: str = ""):
        super().__init__(
            f"The Gemini model ID '{model}' was rejected by the API. Model IDs change: confirm the current "
            f"free-tier IDs in Google AI Studio and set GEMINI_MODEL (and GEMINI_MODEL_LITE). {detail}".strip(),
            retryable=False)
        self.model = model


def available() -> bool:
    return settings.llm_configured and not settings.is_demo


async def _sleep(s: float) -> None:  # patched in tests
    await asyncio.sleep(s)


async def _throttle() -> None:
    global _last_call
    async with _lock:
        gap = 60.0 / max(settings.LLM_RPM, 1)
        wait = _last_call + gap - time.monotonic()
        if wait > 0:
            await _sleep(wait)
        _last_call = time.monotonic()


async def generate(system: str, user: str, schema: dict, model: Optional[str] = None,
                   extra_user_turn: Optional[str] = None, first_user: Optional[str] = None) -> str:
    """Judge call with one fallback: if the main model is rate-limited/overloaded, try the lite model."""
    try:
        return await _generate(system, user, schema, model, extra_user_turn, first_user)
    except LLMUnavailable as e:
        lite = settings.GEMINI_MODEL_LITE
        main = model or get_ctx().model_override or settings.GEMINI_MODEL
        if not e.retryable or not lite or lite == main:
            raise
        get_ctx().add(StepTrace(step="judge", source="gemini", status="fallback", note=f"{main} busy; trying {lite}"))
        return await _generate(system, user, schema, lite, extra_user_turn, first_user)


async def _generate(system: str, user: str, schema: dict, model: Optional[str] = None,
                    extra_user_turn: Optional[str] = None, first_user: Optional[str] = None) -> str:
    """Return raw response text. `extra_user_turn` appends a repair turn after the model's first answer."""
    if faults.is_active("llm_malformed"):
        faults.mark("llm_malformed", "judge", "gemini", "malformed JSON returned (injected)")
        return faults.MALFORMED
    ctx = get_ctx()
    model = model or ctx.model_override or settings.GEMINI_MODEL
    if settings.is_demo:
        raise LLMUnavailable("Demo-seed mode: no live AI call is made, and no recorded AI judgement exists for this "
                             "exact claim and abstract. Set GEMINI_API_KEY for live checks.", retryable=False)
    if not settings.llm_configured:
        raise LLMUnavailable("The AI service is not configured (GEMINI_API_KEY missing).", retryable=False)
    contents = [{"role": "user", "parts": [{"text": user}]}]
    if extra_user_turn:
        contents = [{"role": "user", "parts": [{"text": first_user or user}]},
                    {"role": "model", "parts": [{"text": "(invalid output)"}]},
                    {"role": "user", "parts": [{"text": extra_user_turn}]}]
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseSchema": schema}}
    # Thinking models can take >30 s on structured output; ask for low effort (dropped if the model rejects it).
    use_thinking = bool(settings.GEMINI_THINKING_LEVEL)
    if use_thinking:
        body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": settings.GEMINI_THINKING_LEVEL}
    headers = {"x-goog-api-key": settings.GEMINI_API_KEY or ""}
    last = "server"
    for attempt in range(3):
        await _throttle()
        ctx.live_calls += 1
        retry_after = None
        try:
            r = await get_client().post(ENDPOINT.format(model=model), json=body, headers=headers,
                                        timeout=max(settings.HTTP_TIMEOUT_S, 60))
        except (httpx.TimeoutException, httpx.TransportError):
            last = "timeout"
        else:
            if r.status_code == 200:
                try:
                    return r.json()["candidates"][0]["content"]["parts"][0]["text"]
                except (KeyError, IndexError, ValueError):
                    return ""  # empty/blocked -> caller treats as invalid JSON
            if r.status_code in (400, 404):
                msg = ""
                try:
                    msg = r.json().get("error", {}).get("message", "")
                except ValueError:
                    pass
                low = msg.lower()
                if use_thinking and "think" in low:
                    use_thinking = False
                    body["generationConfig"].pop("thinkingConfig", None)
                    continue
                if r.status_code == 404 or "model" in low and ("not found" in low or "not supported" in low or "invalid" in low):
                    raise LLMModelRejected(model, msg[:160])
                raise LLMUnavailable(f"The AI service rejected the request (HTTP {r.status_code}). {msg[:160]}", retryable=False)
            if r.status_code in (401, 403):
                raise LLMUnavailable("The Gemini API key was rejected. Check GEMINI_API_KEY.", retryable=False)
            if r.status_code == 429 or r.status_code >= 500:
                last = "rate_limited" if r.status_code == 429 else "server"
                retry_after = r.headers.get("Retry-After")
            else:
                raise LLMUnavailable(f"Unexpected AI service response (HTTP {r.status_code}).", retryable=False)
        if attempt < 2:
            d = (2.0, 6.0)[attempt]
            try:
                if retry_after and float(retry_after) <= 30:
                    d = float(retry_after)
            except ValueError:
                pass
            await _sleep(d)
    raise LLMUnavailable(f"The AI service is busy ({last}). Try again in a minute.")
