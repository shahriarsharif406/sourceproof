import json
import re

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from tests.conftest import PAIRS_TEXT, gemini_ok


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_health_makes_no_external_calls(client, mock):
    j = client.get("/api/health").json()
    assert j["status"] == "ok" and j["llm"] == "configured" and j["mode"] == "live" and j["faults_enabled"] is False
    assert mock.calls.call_count == 0


def test_static_root_and_sample(client):
    assert "<html" in client.get("/").text.lower()
    s = client.get("/api/sample").json()
    assert s["mode"] == "essay" and "References" in s["text"] and len(s["expected"]) == 6 and s["seeded"] is True


def test_verify_json_happy_path_in_order(client, world):
    r = client.post("/api/verify", json={"text": PAIRS_TEXT, "mode": "pairs"})
    assert r.status_code == 200
    j = r.json()
    assert [c["id"] for c in j["citations"]] == ["c1", "c2", "c3"]
    assert all(c["verdict"] == "SUPPORTED" and c["evidence_span"] for c in j["citations"])
    s = j["summary"]
    assert s["total"] == 3 and s["counts"]["SUPPORTED"] == 3 and s["data_mode"] == "live" and len(s["input_hash"]) == 64


def test_verify_stream_ndjson_order(client, world):
    r = client.post("/api/verify?stream=1", json={"text": PAIRS_TEXT, "mode": "pairs"})
    assert r.headers["content-type"].startswith("application/x-ndjson")
    evs = [json.loads(l) for l in r.text.strip().splitlines()]
    assert evs[0]["type"] == "parsed" and len(evs[0]["citations"]) == 3 and evs[-1]["type"] == "done"
    ids = [e["result"]["id"] for e in evs if e["type"] == "result"]
    assert sorted(ids) == ["c1", "c2", "c3"]
    assert any(e["type"] == "step" for e in evs)


def test_repeat_run_is_identical_and_fully_cached(client, world):
    a = client.post("/api/verify", json={"text": PAIRS_TEXT, "mode": "pairs"}).json()
    llm_calls = world.llm_route.call_count
    b = client.post("/api/verify", json={"text": PAIRS_TEXT, "mode": "pairs"}).json()
    assert world.llm_route.call_count == llm_calls
    assert b["summary"]["cache_hits"] == 3 and a["summary"]["input_hash"] == b["summary"]["input_hash"]
    strip = lambda j: [(c["verdict"], c["confidence"]) for c in j["citations"]]  # noqa: E731
    assert strip(a) == strip(b)


def test_errors(client):
    r = client.post("/api/verify", json={"text": "short"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_input"
    r = client.post("/api/verify", json={"text": "This text has no citations in it whatsoever, sorry."})
    assert r.status_code == 422 and r.json()["error"]["code"] == "no_citations"
    big = "\n".join(f"Claim {i} is made here. [Smith, 20{10 + i % 9}, 10.9999/t{i}]" for i in range(16))
    r = client.post("/api/verify", json={"text": big, "mode": "pairs"})
    assert r.status_code == 413 and r.json()["error"]["code"] == "too_many_citations"
    assert "Traceback" not in r.text


def test_fault_param_ignored_with_warning_when_disabled(client, world):
    r = client.post("/api/verify?faults=all_sources_down:all", json={"text": PAIRS_TEXT, "mode": "pairs"}).json()
    assert r["summary"]["counts"]["SUPPORTED"] == 3 and "disabled" in r["warnings"][0]


def test_fault_header_works_when_enabled(client, world, monkeypatch):
    monkeypatch.setattr(settings, "ENABLE_FAULTS", True)
    r = client.post("/api/verify", json={"text": PAIRS_TEXT, "mode": "pairs"}, headers={"X-SP-Fault": "all_sources_down@c2"}).json()
    assert [c["verdict"] for c in r["citations"]] == ["SUPPORTED", "UNVERIFIABLE", "SUPPORTED"]


def test_demo_mode_unknown_reference_is_honest(client, monkeypatch, mock):
    monkeypatch.setattr(settings, "DEMO_SEED", "1")
    r = client.post("/api/verify", json={"text": PAIRS_TEXT, "mode": "pairs"}).json()
    c = r["citations"][0]
    assert c["verdict"] == "UNVERIFIABLE" and c["reason_code"] == "sources_unavailable" and "Demo-seed" in c["reason"]
    assert c["retryable"] is False and r["summary"]["data_mode"] == "demo_seed" and mock.calls.call_count == 0


def test_rejected_model_id_surfaces_clear_non_retryable_verdict(client, world):
    world.llm_route.mock(side_effect=lambda req: __import__("httpx").Response(404, json={"error": {"message": "models/test-model is not found"}}))
    r = client.post("/api/verify", json={"text": PAIRS_TEXT, "mode": "pairs"}).json()
    c = r["citations"][0]
    assert c["verdict"] == "UNVERIFIABLE" and c["reason_code"] == "llm_unavailable" and c["retryable"] is False
    assert "Google AI Studio" in c["reason"] and c["paper"] is not None  # existence check still worked
