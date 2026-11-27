import httpx
import pytest

from app.http import SourceError, request_json


async def test_429_429_200_succeeds_with_three_attempts(mock):
    mock.get("https://x.test/a").mock(side_effect=[httpx.Response(429), httpx.Response(429), httpx.Response(200, json={"ok": 1})])
    res = await request_json("https://x.test/a", source="x")
    assert res.data == {"ok": 1} and res.attempts == 3


async def test_three_timeouts_raise_source_error(mock):
    mock.get("https://x.test/b").mock(side_effect=httpx.ReadTimeout("t"))
    with pytest.raises(SourceError) as e:
        await request_json("https://x.test/b", source="x")
    assert e.value.kind == "timeout"


async def test_404_is_clean_none_and_5xx_exhausts(mock):
    mock.get("https://x.test/c").respond(404)
    assert (await request_json("https://x.test/c", source="x")).data is None
    mock.get("https://x.test/d").respond(503)
    with pytest.raises(SourceError) as e:
        await request_json("https://x.test/d", source="x")
    assert e.value.kind == "server"


async def test_demo_mode_makes_no_network_call(mock, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "DEMO_SEED", "1")
    with pytest.raises(SourceError) as e:
        await request_json("https://x.test/e", source="x")
    assert e.value.kind == "demo_seed" and mock.calls.call_count == 0
