"""Shared httpx client with retry/backoff. Raises SourceError after exhaustion."""
from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass
from typing import Optional

import httpx

from .config import settings
from .context import get_ctx
from .schemas import StepTrace

_client: Optional[httpx.AsyncClient] = None
RETRY_STATUS = {429, 500, 502, 503, 504}
BASE_DELAYS = (0.5, 1.5)


class SourceError(Exception):
    def __init__(self, source: str, kind: str = "server", message: str = ""):
        super().__init__(message or f"{source}: {kind}")
        self.source = source
        self.kind = kind  # timeout | rate_limited | server | demo_seed


@dataclass
class HttpResult:
    data: Optional[dict]
    attempts: int


async def _sleep(s: float) -> None:  # patched in tests
    await asyncio.sleep(s)


def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=settings.HTTP_TIMEOUT_S, follow_redirects=True)
    return _client


async def close_client() -> None:
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
    _client = None


def _delay(i: int, retry_after: Optional[str]) -> float:
    if retry_after:
        try:
            ra = float(retry_after)
            if ra <= 5:
                return ra
        except ValueError:
            pass
    return BASE_DELAYS[min(i, len(BASE_DELAYS) - 1)] * random.uniform(0.8, 1.2)


async def request_json(url: str, params: Optional[dict] = None, headers: Optional[dict] = None,
                       source: str = "http", step: str = "resolve", max_attempts: int = 3) -> HttpResult:
    """GET json. data=None means a clean 404. Retries timeouts/connect errors/429/5xx."""
    if settings.is_demo:
        raise SourceError(source, "demo_seed", "demo-seed mode makes no network calls")
    ctx = get_ctx()
    ctx.live_calls += 1
    kind = "server"
    for attempt in range(1, max_attempts + 1):
        retry_after = None
        t0 = time.perf_counter()
        try:
            r = await get_client().get(url, params=params, headers=headers)
            if r.status_code == 404:
                return HttpResult(None, attempt)
            if r.status_code in RETRY_STATUS:
                kind = "rate_limited" if r.status_code == 429 else "server"
                retry_after = r.headers.get("Retry-After")
            elif r.status_code >= 400:
                raise SourceError(source, "server", f"HTTP {r.status_code}")
            else:
                return HttpResult(r.json(), attempt)
        except (httpx.TimeoutException,):
            kind = "timeout"
        except httpx.TransportError:
            kind = "server"
        except ValueError:
            kind = "server"  # bad JSON body
        if attempt < max_attempts:
            ctx.add(StepTrace(step=step, source=source, status="retry", attempts=attempt,
                              ms=int((time.perf_counter() - t0) * 1000), note=kind))
            await _sleep(_delay(attempt - 1, retry_after))
    raise SourceError(source, kind)


async def get_json(url: str, params: Optional[dict] = None, headers: Optional[dict] = None,
                   source: str = "http", step: str = "resolve") -> Optional[dict]:
    return (await request_json(url, params, headers, source, step)).data
