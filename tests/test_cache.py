import time

import pytest

from app import cache
from app.config import settings
from app.http import SourceError
from app.sources import crossref


def test_roundtrip_and_key_stability():
    cache.init_cache()
    cache.set("crossref_doi", "10.1/x", {"a": 1})
    assert cache.get("crossref_doi", "10.1/x") == {"a": 1}
    assert cache.get("crossref_doi", "10.1/y") is None
    assert cache.make_key("ns", {"b": 1, "a": 2}) == cache.make_key("ns", {"a": 2, "b": 1})
    assert cache.count() == 1


def test_ttl_expiry_but_judge_never_expires_and_seeded_never_expires():
    old = int(time.time()) - 31 * 86400
    cache.set("crossref_doi", "d1", {"a": 1}, created_at=old)
    cache.set("judge", ["k"], {"a": 2}, created_at=old)
    cache.set("crossref_doi", "d2", {"a": 3, "_seeded": True}, created_at=old)
    assert cache.get("crossref_doi", "d1") is None
    assert cache.get("judge", ["k"]) == {"a": 2}
    assert cache.get("crossref_doi", "d2")["a"] == 3


async def test_errors_are_not_cached(mock):
    mock.get("https://api.crossref.org/works/10.1/err").respond(500)
    with pytest.raises(SourceError):
        await crossref.get_by_doi("10.1/err")
    assert cache.count() == 0


async def test_clean_404_is_cached_and_use_cache_false_bypasses_read(mock):
    r = mock.get("https://api.crossref.org/works/10.1/none").respond(404)
    assert await crossref.get_by_doi("10.1/none") is None
    assert await crossref.get_by_doi("10.1/none") is None
    assert r.call_count == 1  # second answer from cache
    from app.context import RunContext, set_ctx
    set_ctx(RunContext(use_cache=False))
    assert await crossref.get_by_doi("10.1/none") is None
    assert r.call_count == 2


def test_seed_copied_on_startup_when_cache_missing(tmp_path, monkeypatch):
    seed = tmp_path / "seed.sqlite"
    monkeypatch.setattr(settings, "CACHE_PATH", str(seed))
    cache.set("abstract", "k", {"abstract": "x"})
    monkeypatch.setattr(settings, "CACHE_SEED_PATH", str(seed))
    target = tmp_path / "sub" / "live.sqlite"
    monkeypatch.setattr(settings, "CACHE_PATH", str(target))
    assert cache.init_cache() == "seeded"
    assert cache.get("abstract", "k") == {"abstract": "x"}
    assert cache.init_cache() == "existing"
