import json
import re

import httpx
import pytest

from app import judge, llm
from app.config import settings
from app.schemas import Judgement, ReasonCode, Verdict
from tests.conftest import ABSTRACT, gemini_ok, gemini_text

URL = re.compile(r"https://generativelanguage\.googleapis\.com/.*")
SENT = ABSTRACT.split(". ")[1] + "."


async def test_malformed_twice_returns_none(mock):
    r = mock.post(URL).mock(side_effect=lambda req: gemini_text('{"label": "SUPPORTED", "evidence_quote": '))
    assert await judge.judge("claim text", ABSTRACT) is None
    assert r.call_count == 2  # first try + exactly one repair retry
    body = json.loads(r.calls[1].request.content)
    assert "Your previous output was invalid" in body["contents"][-1]["parts"][0]["text"]


async def test_malformed_then_valid(mock):
    seq = iter([gemini_text("not json"), gemini_ok()])
    mock.post(URL).mock(side_effect=lambda req: next(seq))
    j = await judge.judge("claim text", ABSTRACT)
    assert isinstance(j, Judgement) and j.label == "SUPPORTED"


async def test_judgement_is_cached_per_model_prompt_sentence_abstract(mock):
    r = mock.post(URL).mock(side_effect=lambda req: gemini_ok())
    await judge.judge("claim text", ABSTRACT)
    await judge.judge("claim text", ABSTRACT)
    assert r.call_count == 1
    await judge.judge("another claim", ABSTRACT)
    assert r.call_count == 2


async def test_request_shape_and_key_header(mock):
    r = mock.post(URL).mock(side_effect=lambda req: gemini_ok())
    await judge.judge("claim text", ABSTRACT)
    req = r.calls[0].request
    assert req.headers["x-goog-api-key"] == "test-key" and "test-model:generateContent" in str(req.url)
    body = json.loads(req.content)
    assert body["generationConfig"]["temperature"] == 0 and body["generationConfig"]["responseMimeType"] == "application/json"


def J(label, quote, conf):
    return Judgement(label=label, evidence_quote=quote, reason="r", confidence=conf)


def test_calibrate_ungrounded_quote_abstains():
    c = judge.calibrate(J("SUPPORTED", "This sentence is not in the abstract at all, honestly.", 0.95), ABSTRACT)
    assert c.verdict == Verdict.UNVERIFIABLE and c.reason_code == ReasonCode.EVIDENCE_NOT_IN_ABSTRACT


def test_calibrate_supported_low_conf_becomes_partial():
    c = judge.calibrate(J("SUPPORTED", SENT, 0.6), ABSTRACT)
    assert c.verdict == Verdict.PARTIAL and "60%" in c.why and "70%" in c.why


def test_calibrate_supported_grounded_keeps_label_and_span():
    c = judge.calibrate(J("SUPPORTED", SENT, 0.876), ABSTRACT)
    assert c.verdict == Verdict.SUPPORTED and c.confidence == 0.88
    assert ABSTRACT[c.evidence_span[0]:c.evidence_span[1]] == SENT


def test_calibrate_fuzzy_quote_is_located():
    near = SENT.replace("improved", "improved ").replace("20%", "20 %")
    c = judge.calibrate(J("SUPPORTED", near, 0.9), ABSTRACT)
    assert c.verdict == Verdict.SUPPORTED and c.evidence_span is not None


@pytest.mark.parametrize("label,conf,verdict", [
    ("INSUFFICIENT", 0.9, Verdict.UNVERIFIABLE), ("NOT_SUPPORTED", 0.55, Verdict.UNVERIFIABLE),
    ("NOT_SUPPORTED", 0.65, Verdict.NOT_SUPPORTED), ("PARTIAL", 0.45, Verdict.UNVERIFIABLE),
    ("PARTIAL", 0.5, Verdict.PARTIAL)])
def test_calibrate_thresholds(label, conf, verdict):
    assert judge.calibrate(J(label, SENT if label == "PARTIAL" else "", conf), ABSTRACT).verdict == verdict


async def test_rejected_model_id_gives_clear_error(mock):
    mock.post(URL).respond(404, json={"error": {"message": "models/test-model is not found for API version v1beta"}})
    with pytest.raises(llm.LLMModelRejected) as e:
        await judge.judge("claim", ABSTRACT)
    assert "Google AI Studio" in str(e.value) and "test-model" in str(e.value) and e.value.retryable is False


async def test_429_retries_then_llm_unavailable(mock):
    r = mock.post(URL).respond(429)
    with pytest.raises(llm.LLMUnavailable) as e:
        await judge.judge("claim", ABSTRACT)
    assert r.call_count == 6 and e.value.retryable  # 3 tries on the main model, 3 on the lite fallback
