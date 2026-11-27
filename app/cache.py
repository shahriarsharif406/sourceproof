"""sqlite KV cache. Errors and injected faults are never written by callers."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import time
from typing import Any, Optional

from .config import settings
from .context import get_ctx

DAY = 86400
TTL = {
    "crossref_doi": 30 * DAY, "openalex_doi": 30 * DAY, "s2_doi": 30 * DAY,
    "crossref_q": 30 * DAY, "openalex_q": 30 * DAY, "s2_q": 30 * DAY,
    "abstract": 30 * DAY,
    "judge": None, "parse": None,
}


def _connect() -> sqlite3.Connection:
    d = os.path.dirname(settings.CACHE_PATH)
    if d:
        os.makedirs(d, exist_ok=True)
    con = sqlite3.connect(settings.CACHE_PATH, timeout=10)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, ns TEXT NOT NULL, "
                "value TEXT NOT NULL, created_at INTEGER NOT NULL)")
    return con


def make_key(ns: str, key_parts: Any) -> str:
    return hashlib.sha256((ns + "|" + json.dumps(key_parts, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()


def init_cache() -> str:
    """Copy the committed seed to CACHE_PATH if CACHE_PATH is missing. Returns 'seeded'|'existing'|'empty'."""
    if os.path.exists(settings.CACHE_PATH):
        return "existing"
    if os.path.exists(settings.CACHE_SEED_PATH):
        d = os.path.dirname(settings.CACHE_PATH)
        if d:
            os.makedirs(d, exist_ok=True)
        shutil.copyfile(settings.CACHE_SEED_PATH, settings.CACHE_PATH)
        return "seeded"
    _connect().close()
    return "empty"


def get(ns: str, key_parts: Any, respect_ctx: bool = True) -> Optional[dict]:
    ctx = get_ctx()
    if respect_ctx and not ctx.use_cache:
        return None
    con = _connect()
    try:
        row = con.execute("SELECT value, created_at FROM kv WHERE key=?", (make_key(ns, key_parts),)).fetchone()
    finally:
        con.close()
    if not row:
        return None
    value = json.loads(row[0])
    ttl = TTL.get(ns)
    seeded = isinstance(value, dict) and value.get("_seeded")
    if ttl is not None and not seeded and time.time() - row[1] > ttl:
        return None
    if respect_ctx:
        ctx.cache_hits += 1
        if seeded:
            ctx.seeded = True
    return value


def set(ns: str, key_parts: Any, value: dict, created_at: Optional[int] = None) -> None:  # noqa: A001
    con = _connect()
    try:
        with con:
            con.execute("INSERT OR REPLACE INTO kv(key, ns, value, created_at) VALUES (?,?,?,?)",
                        (make_key(ns, key_parts), ns, json.dumps(value, ensure_ascii=False),
                         int(created_at or time.time())))
    finally:
        con.close()


def count() -> int:
    if not os.path.exists(settings.CACHE_PATH):
        return 0
    con = _connect()
    try:
        return con.execute("SELECT COUNT(*) FROM kv").fetchone()[0]
    finally:
        con.close()
