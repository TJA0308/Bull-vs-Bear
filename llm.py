"""The ONE place that talks to a model.

Everything else (debate, judge, ...) calls ask_llm(). To change the model,
add logging, or switch providers, this is the only file to touch.

Claude models go through the Anthropic SDK. Gemini models (ids starting with
"gemini-") go through Google's REST API with `requests`, so no extra package is
needed; GEMINI_API_KEY is read only when a Gemini model is actually used. This path
is kept for the record but unused: two free Gemini models ran out of daily quota
before finishing, so no saved result comes from them (see the bias.py docstring).
Open-weight models hosted by Groq (the ids in GROQ_MODELS) go through Groq's
OpenAI-compatible REST API the same way; GROQ_API_KEY is read only when one is used.
"""
import json
import os
import time

import anthropic
import requests
from dotenv import load_dotenv

load_dotenv()
client = anthropic.Anthropic()

MODEL = "claude-haiku-5-5"
# Dollars per 1M tokens (input, output). Check the pricing page, these change.
# Haiku's price is for prompts up to 100K tokens; longer prompts cost more, so
# keep filings under that.
#
# gemini-3.8-flash: paid-tier rates from Google's pricing page, checked
# 2026-12-17: $0.75 in / $3.75 out through 2026-12-31, rising to $1.50 / $7.50
# from 2027-01-01. Output includes thinking tokens. The free tier charges nothing
# (and Google may use free-tier content to improve its products); the cost shown
# in the log is what the same tokens would cost on the paid tier.
# gemini-4-hydrogen: paid-tier $1.50 in / $7.50 out, same checked date; its free
# tier is also free of charge.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "gemini-3.8-flash": (0.75, 3.75),
    "gemini-4-hydrogen": (1.50, 7.50),
    # openai/gpt-oss-120b on Groq: the newest rate I found ($0.33 in / $0.71 out,
    # a Dec 2026 report of Groq's price page) comes from a secondary source and is
    # unverified; earlier listings said $0.15 / $0.60. The free tier charges nothing,
    # so this only sizes the "paid-equivalent" cost in the log.
    "openai/gpt-oss-120b": (0.33, 0.71),
}

# Running totals for the whole process, so a debate can report its cost.
totals = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost": 0.0}

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_THINKING_LEVEL = "low"      # same spirit as effort "low" for the Claude calls
GEMINI_THINKING_HEADROOM = 4000    # thinking tokens count toward maxOutputTokens
GEMINI_ATTEMPTS = 5                # tries per call on rate limits and server errors
GEMINI_BACKOFF = 5                 # seconds; doubles each retry (5, 10, 20, 40)
GEMINI_RETRY_STATUS = (429, 500, 502, 503, 504)


GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODELS = {"openai/gpt-oss-120b"}   # open-weight models served by Groq
GROQ_REASONING_EFFORT = "low"           # same spirit as effort "low" for the Claude calls
GROQ_THINKING_HEADROOM = 4000           # reasoning tokens count toward the completion limit
GROQ_ATTEMPTS = 5
GROQ_BACKOFF = 5                        # seconds; doubles each retry
GROQ_RETRY_STATUS = (429, 500, 502, 503, 504)
GROQ_MAX_WAIT = 90                      # never sleep longer than this on one retry


def is_gemini(model):
    return model.startswith("gemini-")


def is_groq(model):
    return model in GROQ_MODELS


def _call_anthropic(model, system, messages, max_tokens):
    """One Claude request. Returns (text, input_tokens, output_tokens)."""
    response = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=messages,
        output_config={"effort": "low"},  # less thinking = cheaper and faster
    )
    if response.stop_reason == "max_tokens":
        raise RuntimeError("Reply was cut off at max_tokens; raise the limit")
    usage = response.usage
    # content is a list of blocks; thinking blocks may come first, so keep text only
    text = "".join(block.text for block in response.content if block.type == "text")
    return text, usage.input_tokens, usage.output_tokens


def _call_gemini(model, system, messages, max_tokens):
    """One Gemini request over REST. Returns (text, input_tokens, output_tokens).

    Output tokens include thinking tokens, which Google bills as output.
    """
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set; add it to .env to use a Gemini model")
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [
            {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
            for m in messages
        ],
        "generationConfig": {
            "maxOutputTokens": max_tokens + GEMINI_THINKING_HEADROOM,
            "thinkingConfig": {"thinkingLevel": GEMINI_THINKING_LEVEL},
        },
    }
    headers = {"x-goog-api-key": key, "Content-Type": "application/json"}  # key stays out of the URL and logs
    url = GEMINI_URL.format(model=model)
    for attempt in range(GEMINI_ATTEMPTS):
        resp = requests.post(url, headers=headers, json=body, timeout=180)
        if resp.status_code == 429 and "PerDay" in resp.text:
            # A per-day quota will not clear in seconds, so retrying only wastes time.
            raise RuntimeError(f"Gemini daily quota used up (HTTP 429): {resp.text[:700]}")
        if resp.status_code in GEMINI_RETRY_STATUS and attempt < GEMINI_ATTEMPTS - 1:
            wait = GEMINI_BACKOFF * 2 ** attempt
            print(f"  [llm] Gemini HTTP {resp.status_code}, retrying in {wait}s")
            time.sleep(wait)
            continue
        break
    if resp.status_code != 200:
        raise RuntimeError(f"Gemini HTTP {resp.status_code}: {resp.text[:300]}")

    data = resp.json()
    candidates = data.get("candidates") or []
    if not candidates:
        reason = (data.get("promptFeedback") or {}).get("blockReason", "no candidates")
        raise RuntimeError(f"Gemini returned no reply ({reason})")
    cand = candidates[0]
    finish = cand.get("finishReason", "")
    if finish == "MAX_TOKENS":
        raise RuntimeError("Reply was cut off at max_tokens; raise the limit")
    parts = (cand.get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if not text.strip():
        raise RuntimeError(f"Gemini returned an empty reply (finishReason {finish or 'none'})")
    usage = data.get("usageMetadata") or {}
    out_tokens = usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)
    return text, usage.get("promptTokenCount", 0), out_tokens


def _groq_is_daily_limit(text):
    """True when a 429 says a per-day limit (requests or tokens) is used up."""
    low = text.lower()
    return "per day" in low or "(rpd)" in low or "(tpd)" in low


def _call_groq(model, system, messages, max_tokens):
    """One Groq request over its OpenAI-compatible REST API.

    Returns (text, input_tokens, output_tokens). completion_tokens already
    includes the model's reasoning tokens.
    """
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY is not set; add it to .env to use a Groq model")
    body = {
        "model": model,
        "messages": [{"role": "system", "content": system}] + [
            {"role": m["role"], "content": m["content"]} for m in messages
        ],
        "max_completion_tokens": max_tokens + GROQ_THINKING_HEADROOM,
        "reasoning_effort": GROQ_REASONING_EFFORT,
    }
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    for attempt in range(GROQ_ATTEMPTS):
        resp = requests.post(GROQ_URL, headers=headers, json=body, timeout=180)
        if resp.status_code == 429 and _groq_is_daily_limit(resp.text):
            # A per-day limit will not clear in seconds, so retrying only wastes time.
            raise RuntimeError(f"Groq daily limit used up (HTTP 429): {resp.text[:700]}")
        if resp.status_code in GROQ_RETRY_STATUS and attempt < GROQ_ATTEMPTS - 1:
            wait = GROQ_BACKOFF * 2 ** attempt
            try:                                   # a per-minute limit says how long to wait
                wait = max(wait, float(resp.headers.get("retry-after", 0)))
            except (AttributeError, TypeError, ValueError):
                pass
            wait = min(wait, GROQ_MAX_WAIT)
            print(f"  [llm] Groq HTTP {resp.status_code}, retrying in {wait:g}s")
            time.sleep(wait)
            continue
        break
    if resp.status_code != 200:
        raise RuntimeError(f"Groq HTTP {resp.status_code}: {resp.text[:300]}")

    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("Groq returned no reply")
    choice = choices[0]
    finish = choice.get("finish_reason", "")
    if finish == "length":
        raise RuntimeError("Reply was cut off at max_tokens; raise the limit")
    text = (choice.get("message") or {}).get("content") or ""
    if not text.strip():
        raise RuntimeError(f"Groq returned an empty reply (finish_reason {finish or 'none'})")
    usage = data.get("usage") or {}
    return text, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)


def ask_llm(system, messages, max_tokens=4000, model=None):
    """Send one request. Returns the reply text.

    model defaults to MODEL; pass another (it must be in PRICES) to use a
    different one for a single call, e.g. a different judge.

    messages is the conversation so far: a list of
    {"role": "user" | "assistant", "content": "..."} dicts.
    The models have no memory between calls, so we resend it every time.
    """
    model = model or MODEL
    if model not in PRICES:
        raise ValueError(f"No price known for {model!r}; add it to PRICES in llm.py")
    price_in, price_out = PRICES[model]
    if is_gemini(model):
        call = _call_gemini
    elif is_groq(model):
        call = _call_groq
    else:
        call = _call_anthropic
    text, tokens_in, tokens_out = call(model, system, messages, max_tokens)

    cost = (tokens_in * price_in + tokens_out * price_out) / 1_000_000
    totals["calls"] += 1
    totals["input_tokens"] += tokens_in
    totals["output_tokens"] += tokens_out
    totals["cost"] += cost
    print(f"  [llm] in={tokens_in:,} out={tokens_out:,} cost=${cost:.4f}")
    return text


def parse_json(text):
    """Pull the first JSON object out of a model reply.

    The model may add words before or after the JSON, so we start at the
    first "{" and let raw_decode read exactly one object, ignoring the rest.
    """
    start = text.find("{")
    if start == -1:
        raise ValueError(f"No JSON object in reply: {text[:300]!r}")
    try:
        obj, _ = json.JSONDecoder().raw_decode(text, start)
    except json.JSONDecodeError as e:
        raise ValueError(f"Bad JSON ({e}) in reply: {text[:300]!r}") from e
    return obj
