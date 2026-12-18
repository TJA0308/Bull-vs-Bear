"""Offline tests for the Gemini path in llm.py. requests.post is replaced, so no
network call and no key are needed."""
import pytest

import llm

MODEL = "gemini-3.8-flash"


class FakeResp:
    def __init__(self, status=200, data=None, text="", headers=None):
        self.status_code = status
        self._data = data or {}
        self.text = text or str(self._data)
        self.headers = headers or {}

    def json(self):
        return self._data


def good(text='{"winner": "bear"}', prompt=1000, out=50, thoughts=200):
    return FakeResp(200, {
        "candidates": [{"content": {"parts": [{"text": "thinking...", "thought": True}, {"text": text}]},
                        "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": prompt, "candidatesTokenCount": out, "thoughtsTokenCount": thoughts},
    })


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    monkeypatch.setattr(llm, "totals", {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost": 0.0})


def fake_post(monkeypatch, responses):
    calls = []

    def post(url, headers=None, json=None, timeout=None):
        calls.append({"url": url, "headers": headers, "json": json})
        return responses.pop(0)

    monkeypatch.setattr(llm.requests, "post", post)
    return calls


def test_request_has_key_in_header_not_url_and_maps_roles(monkeypatch):
    calls = fake_post(monkeypatch, [good()])
    msgs = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}, {"role": "user", "content": "again"}]
    llm.ask_llm("be a judge", msgs, max_tokens=1000, model=MODEL)
    c = calls[0]
    assert c["url"].endswith(f"/models/{MODEL}:generateContent")
    assert "test-key-not-real" not in c["url"]
    assert c["headers"]["x-goog-api-key"] == "test-key-not-real"
    body = c["json"]
    assert body["systemInstruction"]["parts"][0]["text"] == "be a judge"
    assert [m["role"] for m in body["contents"]] == ["user", "model", "user"]
    assert body["generationConfig"]["maxOutputTokens"] == 1000 + llm.GEMINI_THINKING_HEADROOM
    assert body["generationConfig"]["thinkingConfig"]["thinkingLevel"] == llm.GEMINI_THINKING_LEVEL


def test_reply_text_skips_thought_parts_and_tokens_include_thinking(monkeypatch):
    fake_post(monkeypatch, [good(text="the verdict", prompt=1000, out=50, thoughts=200)])
    assert llm.ask_llm("s", [{"role": "user", "content": "x"}], model=MODEL) == "the verdict"
    assert llm.totals["calls"] == 1
    assert llm.totals["input_tokens"] == 1000
    assert llm.totals["output_tokens"] == 250                      # 50 reply + 200 thinking
    price_in, price_out = llm.PRICES[MODEL]
    assert llm.totals["cost"] == pytest.approx((1000 * price_in + 250 * price_out) / 1_000_000)


def test_rate_limit_is_retried_then_succeeds(monkeypatch):
    calls = fake_post(monkeypatch, [FakeResp(429, text="slow down"), FakeResp(503, text="busy"), good()])
    assert llm.ask_llm("s", [{"role": "user", "content": "x"}], model=MODEL)
    assert len(calls) == 3


def test_gives_up_after_the_last_attempt(monkeypatch):
    fake_post(monkeypatch, [FakeResp(429, text="slow down")] * llm.GEMINI_ATTEMPTS)
    with pytest.raises(RuntimeError, match="429"):
        llm.ask_llm("s", [{"role": "user", "content": "x"}], model=MODEL)


def test_daily_quota_fails_fast_without_retrying(monkeypatch):
    daily = FakeResp(429, text='{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}')
    calls = fake_post(monkeypatch, [daily, good()])
    with pytest.raises(RuntimeError, match="daily quota"):
        llm.ask_llm("s", [{"role": "user", "content": "x"}], model=MODEL)
    assert len(calls) == 1


def test_other_errors_are_not_retried(monkeypatch):
    calls = fake_post(monkeypatch, [FakeResp(400, text="bad request")])
    with pytest.raises(RuntimeError, match="400"):
        llm.ask_llm("s", [{"role": "user", "content": "x"}], model=MODEL)
    assert len(calls) == 1


def test_blocked_prompt_raises_with_the_reason(monkeypatch):
    fake_post(monkeypatch, [FakeResp(200, {"promptFeedback": {"blockReason": "SAFETY"}})])
    with pytest.raises(RuntimeError, match="SAFETY"):
        llm.ask_llm("s", [{"role": "user", "content": "x"}], model=MODEL)


def test_empty_and_truncated_replies_raise(monkeypatch):
    empty = FakeResp(200, {"candidates": [{"content": {"parts": []}, "finishReason": "SAFETY"}]})
    cut = FakeResp(200, {"candidates": [{"content": {"parts": [{"text": "{\"win"}]}, "finishReason": "MAX_TOKENS"}]})
    fake_post(monkeypatch, [empty, cut])
    with pytest.raises(RuntimeError, match="empty reply"):
        llm.ask_llm("s", [{"role": "user", "content": "x"}], model=MODEL)
    with pytest.raises(RuntimeError, match="cut off"):
        llm.ask_llm("s", [{"role": "user", "content": "x"}], model=MODEL)


def test_missing_key_fails_before_any_request(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    calls = fake_post(monkeypatch, [good()])
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        llm.ask_llm("s", [{"role": "user", "content": "x"}], model=MODEL)
    assert calls == []


def test_unknown_model_is_refused_before_any_request(monkeypatch):
    calls = fake_post(monkeypatch, [good()])
    with pytest.raises(ValueError, match="No price known"):
        llm.ask_llm("s", [{"role": "user", "content": "x"}], model="gemini-typo")
    assert calls == []


def test_claude_models_do_not_touch_the_gemini_path(monkeypatch):
    assert not llm.is_gemini("claude-haiku-5-5")
    assert llm.is_gemini("gemini-3.8-flash")
    assert set(llm.PRICES) >= {"claude-haiku-5-5", "claude-sonnet-5-5", "gemini-3.8-flash"}
