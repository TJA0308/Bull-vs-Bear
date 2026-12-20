"""Offline tests for the Groq path in llm.py. requests.post is replaced, so no
network call and no key are needed."""
import pytest

import llm
from tests.test_llm import FakeResp

MODEL = "openai/gpt-oss-120b"


def good(text='{"winner": "bear"}', prompt=1000, completion=250):
    return FakeResp(200, {
        "choices": [{"message": {"role": "assistant", "content": text, "reasoning": "thinking..."},
                     "finish_reason": "stop"}],
        "usage": {"prompt_tokens": prompt, "completion_tokens": completion},
    })


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    monkeypatch.setattr(llm, "totals", {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost": 0.0})


def fake_post(monkeypatch, responses):
    calls = []

    def post(url, headers=None, json=None, timeout=None):
        calls.append({"url": url, "headers": headers, "json": json})
        return responses.pop(0)

    monkeypatch.setattr(llm.requests, "post", post)
    return calls


def ask(**kw):
    return llm.ask_llm("s", [{"role": "user", "content": "x"}], model=MODEL, **kw)


def test_request_shape_key_in_header_and_system_first(monkeypatch):
    calls = fake_post(monkeypatch, [good()])
    msgs = [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}, {"role": "user", "content": "again"}]
    llm.ask_llm("be a judge", msgs, max_tokens=1000, model=MODEL)
    c = calls[0]
    assert c["url"] == llm.GROQ_URL
    assert c["headers"]["Authorization"] == "Bearer test-key-not-real"
    body = c["json"]
    assert body["model"] == MODEL
    assert [m["role"] for m in body["messages"]] == ["system", "user", "assistant", "user"]
    assert body["messages"][0]["content"] == "be a judge"
    assert body["max_completion_tokens"] == 1000 + llm.GROQ_THINKING_HEADROOM
    assert body["reasoning_effort"] == llm.GROQ_REASONING_EFFORT


def test_reply_text_and_token_bookkeeping(monkeypatch):
    fake_post(monkeypatch, [good(text="the verdict", prompt=1000, completion=250)])
    assert ask() == "the verdict"
    assert llm.totals["calls"] == 1
    assert llm.totals["input_tokens"] == 1000
    assert llm.totals["output_tokens"] == 250
    price_in, price_out = llm.PRICES[MODEL]
    assert llm.totals["cost"] == pytest.approx((1000 * price_in + 250 * price_out) / 1_000_000)


def test_per_minute_limit_is_retried_and_honours_retry_after(monkeypatch):
    slept = []
    monkeypatch.setattr(llm.time, "sleep", slept.append)
    minute = FakeResp(429, text="Rate limit reached ... on tokens per minute (TPM)", headers={"retry-after": "30"})
    calls = fake_post(monkeypatch, [minute, FakeResp(503, text="busy"), good()])
    assert ask()
    assert len(calls) == 3
    assert slept[0] == 30            # waited the time Groq asked for, not the shorter default


def test_wait_is_capped(monkeypatch):
    slept = []
    monkeypatch.setattr(llm.time, "sleep", slept.append)
    fake_post(monkeypatch, [FakeResp(429, text="TPM", headers={"retry-after": "3000"}), good()])
    ask()
    assert slept == [llm.GROQ_MAX_WAIT]


def test_gives_up_after_the_last_attempt(monkeypatch):
    fake_post(monkeypatch, [FakeResp(429, text="slow down")] * llm.GROQ_ATTEMPTS)
    with pytest.raises(RuntimeError, match="429"):
        ask()


@pytest.mark.parametrize("message", [
    "Rate limit reached for model on requests per day (RPD): Limit 1000",
    "Rate limit reached for model on tokens per day (TPD): Limit 200000",
])
def test_daily_limit_fails_fast_without_retrying(monkeypatch, message):
    calls = fake_post(monkeypatch, [FakeResp(429, text=message), good()])
    with pytest.raises(RuntimeError, match="daily limit"):
        ask()
    assert len(calls) == 1


def test_other_errors_are_not_retried(monkeypatch):
    calls = fake_post(monkeypatch, [FakeResp(400, text="bad request")])
    with pytest.raises(RuntimeError, match="400"):
        ask()
    assert len(calls) == 1


def test_empty_and_truncated_replies_raise(monkeypatch):
    empty = FakeResp(200, {"choices": [{"message": {"content": ""}, "finish_reason": "stop"}]})
    cut = FakeResp(200, {"choices": [{"message": {"content": "{\"win"}, "finish_reason": "length"}]})
    none = FakeResp(200, {"choices": []})
    fake_post(monkeypatch, [empty, cut, none])
    with pytest.raises(RuntimeError, match="empty reply"):
        ask()
    with pytest.raises(RuntimeError, match="cut off"):
        ask()
    with pytest.raises(RuntimeError, match="no reply"):
        ask()


def test_missing_key_fails_before_any_request(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    calls = fake_post(monkeypatch, [good()])
    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        ask()
    assert calls == []


def test_routing_keeps_the_other_providers_apart():
    assert llm.is_groq(MODEL)
    assert not llm.is_groq("claude-haiku-5-5") and not llm.is_groq("gemini-4-hydrogen")
    assert not llm.is_gemini(MODEL)
    assert MODEL in llm.PRICES
