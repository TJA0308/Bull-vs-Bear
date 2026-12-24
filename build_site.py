"""Build site/data.js from the saved debates and bias results.

Run locally after generating debates (it reads the cached filings in data/raw,
so it needs no network and no API key):

    python build_site.py

The site itself is static: site/index.html + site/style.css + site/app.js +
site/data.js. GitHub Actions only has to publish the site/ folder.
"""
import glob
import hashlib
import inspect
import json
import os
import re
import statistics as st
from datetime import datetime, timezone

from rapidfuzz import fuzz

import bias
import citations
import debate as debate_mod
import xbrl
from citations import MIN_WORDS, normalize, verify_quote
from fetch import (ITEM_1A_END, ITEM_1A_START, ITEM_7_END, ITEM_7_START,
                   extract_section, get_10k_by_accession, get_cik, get_filing_html,
                   html_to_text)

REPO_URL = "https://github.com/TJA0308/Bull-vs-Bear"
OUT_PATH = os.path.join("site", "data.js")
CONTEXT_CHARS = 320  # filing text shown on each side of a quote

NAMES = {
    "AAPL": "Apple", "MSFT": "Microsoft", "NVDA": "NVIDIA", "TSLA": "Tesla",
    "AMZN": "Amazon", "GOOGL": "Alphabet", "META": "Meta", "NFLX": "Netflix",
    "AMD": "AMD", "ADBE": "Adobe", "CRM": "Salesforce", "COST": "Costco",
    "WMT": "Walmart", "KO": "Coca-Cola", "PEP": "PepsiCo", "NKE": "Nike",
}


def collapse(text):
    """Same steps as citations.normalize but keeps the original case,
    so match positions line up 1:1 and we can show readable context."""
    text = text.replace("’", "'").replace("‘", "'")
    text = text.replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip()


_filing_cache = {}


def download_saved_filing(ticker, accession):
    """Fetch the exact 10-K a saved debate used into the cache.

    A newer 10-K may have been filed since, so ask for the saved accession,
    not the latest. Needs SEC_USER_AGENT, like fetch.py.
    """
    cik = get_cik(ticker)
    filing = get_10k_by_accession(cik, accession)
    print(f"{ticker}: downloading the saved 10-K {accession} (not in data/raw)")
    get_filing_html(ticker, cik, filing)


def filing_text(ticker, accession):
    """The exact text the agents saw, rebuilt from the cached 10-K HTML.

    The accession number comes from the saved debate, so a newer 10-K cached
    later can never be mistaken for the one the agents read.
    """
    key = (ticker, accession)
    if key in _filing_cache:
        return _filing_cache[key]
    path = os.path.join("data", "raw", f"{ticker}_{accession}.html")
    if not os.path.exists(path):
        download_saved_filing(ticker, accession)
    with open(path, encoding="utf-8") as f:
        text = html_to_text(f.read())
    combined = (
        "RISK FACTORS (Item 1A):\n" + extract_section(text, ITEM_1A_START, ITEM_1A_END)
        + "\n\nMANAGEMENT'S DISCUSSION AND ANALYSIS (Item 7):\n"
        + extract_section(text, ITEM_7_START, ITEM_7_END)
    )
    display = collapse(combined)
    norm = normalize(combined)
    _filing_cache[key] = (display, norm, combined)
    return _filing_cache[key]


def trim_to_words(s, from_left):
    """Drop a partial word at the cut edge."""
    if from_left:
        i = s.find(" ")
        return s[i + 1:] if 0 < i < 30 else s
    i = s.rfind(" ")
    return s[:i] if i > len(s) - 30 else s


def locate(quote, ticker, accession):
    """Where in the filing does this quote (approximately) appear?"""
    display, norm, _ = filing_text(ticker, accession)
    qn = normalize(quote)
    if len(display) != len(norm) or len(qn.split()) < MIN_WORDS:
        return None  # positions would not line up, or quote too short to place
    idx = norm.find(qn)
    if idx >= 0:
        start, end = idx, idx + len(qn)
    else:
        al = fuzz.partial_ratio_alignment(qn, norm)
        start, end = al.dest_start, al.dest_end
    pre = trim_to_words(display[max(0, start - CONTEXT_CHARS):start], True)
    post = trim_to_words(display[end:end + CONTEXT_CHARS], False)
    return {"pre": pre, "match": display[start:end], "post": post}


def load_xbrl_report():
    """The saved dollar-figure check (python xbrl.py), or None if it was never run."""
    if not os.path.exists(xbrl.RESULTS_PATH):
        return None
    with open(xbrl.RESULTS_PATH, encoding="utf-8") as f:
        return json.load(f)


def figure_marks(report, d):
    """Where each checked dollar figure sits in a debate's text, for underlining.

    {(round, side, where, index): [{"s": start, "e": end, "k": status, ...}]}.
    Empty unless the saved report is about THIS debate's filing and every
    position still lands on the figure it names, so a stale report can never
    underline the wrong words.
    """
    company = (report or {}).get("per_company", {}).get(d["ticker"])
    if not company or company["accession"] != d["filing"]["accession"]:
        return {}
    texts = {(r, side, where, i): text for side, r, where, i, text in xbrl.debate_texts(d)}
    marks = {}
    for res in company["results"]:
        key = (res["round"], res["side"], res["where"], res.get("index"))
        if texts.get(key, "")[res["start"]:res["end"]] != res["figure"]:
            return {}
        mark = {"s": res["start"], "e": res["end"], "k": res["status"], "p": res["comparison"],
                "c": res["concepts"][:1]}
        marks.setdefault(key, []).append(mark)
    return marks


def slim_debate(d, report=None):
    """Keep what the page needs; attach filing context to each quote."""
    marks = figure_marks(report, d)
    rounds = []
    for r in d["rounds"]:
        entry = {"round": r["round"]}
        for side in ("bull", "bear"):
            turn = r[side]
            claims = []
            for i, c in enumerate(turn["claims"]):
                claim = {
                    "claim": c.get("claim", ""),
                    "quote": c.get("quote", ""),
                    "verified": c["verified"],
                    "score": c["score"],
                    "ctx": locate(c.get("quote", ""), d["ticker"], d["filing"]["accession"]),
                }
                if marks.get((r["round"], side, "claim", i)):
                    claim["figs"] = marks[(r["round"], side, "claim", i)]
                claims.append(claim)
            entry[side] = {"argument": turn["argument"], "claims": claims}
            if marks.get((r["round"], side, "argument", 0)):
                entry[side]["figs"] = marks[(r["round"], side, "argument", 0)]
        rounds.append(entry)
    return {
        "ticker": d["ticker"],
        "name": NAMES.get(d["ticker"], d["ticker"]),
        "filingDate": d["filing"]["date"],
        "accession": d["filing"]["accession"],
        "model": d["model"],
        "bullFirst": d["bull_first"],
        "rounds": rounds,
        "citations": d["citations"],
        "judge": d["judge"],
        "usage": d["usage"],
    }


def load_debates(folder, report=None):
    out = {}
    for p in sorted(glob.glob(os.path.join(folder, "*.json"))):
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        out[d["ticker"]] = slim_debate(d, report)
    return out


def xbrl_summary(report):
    """The dollar-figure check, shaped for the page, or None if it was never run."""
    if not report:
        return None
    rows = [r for c in report["per_company"].values() for r in c["results"]]
    rate = lambda cell: cell[0] / cell[1] if cell[1] else 0
    by_digits = []
    for b in xbrl.BUCKETS:
        s, c = report["by_digits"][b], report["controls"][b]
        by_digits.append({"digits": b, "figures": s["figures"], "found": xbrl.supported_share(s),
                          "wrongCompany": rate(c["wrong_company"]), "offByOne": rate(c["off_by_one"])})
    return {
        "figures": report["overall"]["figures"],
        "debates": sum(1 for c in report["per_company"].values() if c["figures"]),
        "counts": {s: report["overall"][s] for s in xbrl.STATUSES},
        "afterFrom": sum(1 for r in rows if r["status"] == "tagged_prior" and r["comparison"]),
        "freeCashFlow": sum(1 for r in rows if r["status"] == "not_found"
                            and "free cash flow" in r["context"].lower()),
        "byDigits": by_digits,
    }


# ---- checker experiment ------------------------------------------------

def stable_int(*parts):
    h = hashlib.sha256("|".join(parts).encode()).hexdigest()
    return int(h[:8], 16)


def swap_one_word(q):
    words = q.split()
    i = stable_int(q) % len(words)
    words[i] = "zebra"
    return " ".join(words)


def drop_two_words(q):
    words = q.split()
    m = len(words) // 2
    return " ".join(words[:m] + words[m + 2:])


def change_one_number(q):
    """Change the last digit of the first number; None if the quote has no number."""
    m = citations.NUMBER.search(q)
    if not m:
        return None
    digits = m.group(0)
    last = int(digits[-1]) if digits[-1].isdigit() else None
    if last is None:
        return None
    return q[:m.start()] + digits[:-1] + str((last + 3) % 10) + q[m.end():]


def checker_experiment(debates):
    tickers = list(debates)
    rows = {"real": [], "swap": [], "drop": [], "number": [], "wrong": []}
    short = 0
    for t in tickers:
        _, _, combined = filing_text(t, debates[t]["accession"])
        other = tickers[(tickers.index(t) + 1) % len(tickers)]
        _, _, other_text = filing_text(other, debates[other]["accession"])
        for r in debates[t]["rounds"]:
            for side in ("bull", "bear"):
                for c in r[side]["claims"]:
                    q = c["quote"]
                    if len(q.split()) < MIN_WORDS:
                        short += 1
                        continue
                    label = q if len(q) <= 150 else q[:147] + "..."
                    variants = {
                        "real": (q, combined), "swap": (swap_one_word(q), combined),
                        "drop": (drop_two_words(q), combined), "wrong": (q, other_text),
                    }
                    changed = change_one_number(q)
                    if changed:
                        variants["number"] = (changed, combined)
                    for kind, (text, source) in variants.items():
                        if len(text.split()) < MIN_WORDS:
                            continue  # would fail the length rule, not the match; not informative
                        ok, score = verify_quote(text, source)
                        rows[kind].append({"t": t, "s": round(score, 1), "v": ok,
                                           "q": text if len(text) <= 150 else text[:147] + "..."})
    return {"rows": rows, "tooShort": short, "threshold": 90}


# ---- bias results ------------------------------------------------------

# Two-sided 95% t critical values by degrees of freedom (n - 1). With only
# ~16 debates, 1.96 would make the range too narrow.
T_95 = {5: 2.571, 8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160,
        14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086}


def variant_summary(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        results = json.load(f)
    ok = {t: r for t, r in results.items() if "bull_first" in r}
    if not ok:
        return None
    summary = bias.analyze(results)

    counts = {"bull": 0, "bear": 0, "tie": 0}
    for r in ok.values():
        for k in ("bull_first", "bear_first"):
            for j in r[k]:
                counts[j["winner"]] += 1

    # Per-debate position bonus: half the margin gap between the two listing orders.
    bonuses = []
    for r in ok.values():
        mb = st.mean(j["margin"] for j in r["bull_first"])
        mr = st.mean(j["margin"] for j in r["bear_first"])
        bonuses.append((mb - mr) / 2)
    mean_b = st.mean(bonuses)
    se = st.stdev(bonuses) / len(bonuses) ** 0.5 if len(bonuses) > 1 else 0.0
    crit = T_95.get(len(bonuses) - 1, 1.96)  # small samples need a wider range than 1.96

    rows = {t: {"bullListedFirst": [{"w": j["winner"], "m": j["margin"]} for j in r["bull_first"]],
                "bearListedFirst": [{"w": j["winner"], "m": j["margin"]} for j in r["bear_first"]]}
            for t, r in ok.items()}
    failed = {t: r["error"] for t, r in results.items() if "error" in r}
    return {"summary": summary, "counts": counts, "bonusMean": round(mean_b, 2),
            "bonusLo": round(mean_b - crit * se, 2), "bonusHi": round(mean_b + crit * se, 2),
            "rows": rows, "failed": failed}


def chronological_summary():
    """Both setups re-judged in speaking order (bias.py --chrono), or None."""
    results = bias.load_results(bias.CHRONO_PATH)
    out = {"base": bias.analyze_chronological(results.get("base", {})),
           "bearFirst": bias.analyze_chronological(results.get("bear-first", {}))}
    return out if out["base"] and out["bearFirst"] else None


def _counts_and_margin(runs_by_ticker):
    runs = [r for rs in runs_by_ticker.values() for r in rs]
    counts = {k: sum(1 for r in runs if r["winner"] == k) for k in ("bull", "tie", "bear")}
    return {"counts": counts, "judgments": len(runs), "debates": len(runs_by_ticker),
            "meanMargin": round(st.mean(r["margin"] for r in runs), 2)}


def _judge_setups(first, second):
    """Per setup, the counts and margins of two judges on the debates both judged."""
    setups = {}
    for key, name in (("base", "base"), ("bearFirst", "bear-first")):
        a, b = first.get(name, {}), second.get(name, {})
        common = sorted(set(a) & set(b))
        if common:
            setups[key] = {"first": _counts_and_margin({t: a[t] for t in common}),
                           "second": _counts_and_margin({t: b[t] for t in common})}
    return setups


# Judges from other model families (Phase E), each compared with the first judge.
# Skipped quietly until their results file exists.
EXTRA_JUDGES = ["openai/gpt-oss-120b"]


def extra_judges_summary(first):
    out = []
    for model in EXTRA_JUDGES:
        comp = bias.compare_judges(first, bias.load_results(bias.chrono_path(model)))
        if comp is None:
            continue
        other = bias.load_results(bias.chrono_path(model))
        out.append({"model": model, "setups": _judge_setups(first, other), "debates": comp["debates"],
                    "bearShare": comp["bear_share_other"], "meanMargin": comp["mean_margin_other"],
                    "shiftPoints": comp["shift_points"], "verdict": comp["verdict"],
                    "kinder": comp["debates_other_kinder_to_bull"], "harsher": comp["debates_other_harsher_on_bull"]})
    return out


def judges_summary(other_model="claude-sonnet-5-5"):
    """Phase B: the same saved debates judged by two models (speaking order), or None.
    `extra` lists any further judges from other model families (Phase E)."""
    first = bias.load_results(bias.CHRONO_PATH)
    second = bias.load_results(bias.chrono_path(other_model))
    comp = bias.compare_judges(first, second)
    if comp is None:
        return None
    return {"firstModel": bias.MODEL, "secondModel": other_model, "setups": _judge_setups(first, second),
            "debates": comp["debates"], "shiftPoints": comp["shift_points"], "verdict": comp["verdict"],
            "kinder": comp["debates_other_kinder_to_bull"], "harsher": comp["debates_other_harsher_on_bull"],
            "bearBase": comp["bear_share_base"], "bearOther": comp["bear_share_other"],
            "bigRule": bias.DRIFT_BIG, "smallRule": bias.DRIFT_SMALL,
            "extra": extra_judges_summary(first)}


def noise_summary():
    """Phase C: rerun and balanced-input debates judged by the original judge, or None."""
    import phase_c
    saved = bias.load_results(phase_c.RESULTS_PATH)
    original = phase_c.load_original()
    rerun, balanced = saved.get("rerun", {}), saved.get("balanced", {})
    comp = phase_c.compare_conditions(original, rerun, balanced)
    if comp is None:
        return None
    common = sorted(set(original) & set(rerun) & set(balanced))
    pick = lambda runs: {t: runs[t] for t in common}
    return {"debates": comp["debates"], "noiseGap": comp["noise_gap"], "effect": comp["effect"],
            "verdict": comp["verdict"], "agreement": comp["same_company_agreement"],
            "noiseLimit": phase_c.DRIFT_BIG,
            "conditions": {"original": _counts_and_margin(pick(original)),
                           "rerun": _counts_and_margin(pick(rerun)),
                           "balanced": _counts_and_margin(pick(balanced))},
            "perCompany": {t: {"original": round(phase_c.bear_share({t: original[t]})),
                               "rerun": round(phase_c.bear_share({t: rerun[t]}))} for t in common}}


def repeats_summary():
    """Phase D: five independent draws per input condition, or None."""
    import phase_d
    a = phase_d.analyze(phase_d.load_draws())
    if a["n_full"] < 2 or a["n_balanced"] < 2:
        return None
    r = lambda x: round(x, 2)
    return {"nFull": a["n_full"], "nBalanced": a["n_balanced"],
            "fullScores": [r(x) for x in a["full_scores"]], "balancedScores": [r(x) for x in a["balanced_scores"]],
            "fullMean": r(a["full_mean"]), "fullHalf": r(a["full_half"]),
            "balancedMean": r(a["balanced_mean"]), "balancedHalf": r(a["balanced_half"]),
            "effect": r(a["effect"]), "effectHalf": r(a["effect_half"]),
            "edge": a["edge"], "input": a["input"], "effectPoints": phase_d.EFFECT_POINTS,
            "bearShare": a["bear_share"]}


def parse_prompts():
    return {
        "bull": debate_mod.SIDE_PROMPTS["bull"],
        "bear": debate_mod.SIDE_PROMPTS["bear"],
        "outputFormat": debate_mod.OUTPUT_FORMAT,
        "judge": debate_mod.JUDGE_SYSTEM,
    }


def main():
    report = load_xbrl_report()
    base = load_debates("debates", report)
    variant = load_debates(os.path.join("debates", "variants", "bear-first"))

    quotes = sum(d["citations"]["overall"]["total"] for d in base.values())
    verified = sum(d["citations"]["overall"]["verified"] for d in base.values())
    cost = sum(d["usage"]["cost_usd"] for d in base.values())
    n_calls = sum(d["usage"]["calls"] for d in base.values())
    tokens_in = sum(d["usage"]["input_tokens"] for d in base.values())

    data = {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "repo": REPO_URL,
        "model": next(iter(base.values()))["model"],
        "meta": {
            "debates": len(base), "quotes": quotes, "verified": verified,
            "costPerDebate": round(cost / len(base), 4), "callsPerDebate": round(n_calls / len(base)),
            "tokensInPerDebate": round(tokens_in / len(base)),
        },
        "debates": {"base": base, "bearFirst": variant},
        "bias": {"base": variant_summary(bias.results_path("base")),
                 "bearFirst": variant_summary(bias.results_path("bear-first")),
                 "chrono": chronological_summary(),
                 "judges": judges_summary(),
                 "noise": noise_summary(),
                 "repeats": repeats_summary()},
        "checker": checker_experiment(base),
        "xbrl": xbrl_summary(report),
        "prompts": parse_prompts(),
        "code": {"verify": inspect.getsource(citations.verify_quote),
                 "normalize": inspect.getsource(citations.normalize)},
    }

    os.makedirs("site", exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write("// Generated by build_site.py. Do not edit by hand.\n")
        f.write("window.SITE_DATA = ")
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")

    kb = os.path.getsize(OUT_PATH) / 1024
    print(f"wrote {OUT_PATH} ({kb:,.0f} KB): {len(base)} base debates, "
          f"{len(variant)} bear-first debates, {quotes} quotes")
    for name, key in (("base", "base"), ("bear-first", "bearFirst")):
        b = data["bias"][key]
        print(f"bias[{name}]:", "none yet" if b is None else f"{b['summary']['debates']} debates, counts {b['counts']}")
    ck = data["checker"]["rows"]
    print("checker rows:", {k: len(v) for k, v in ck.items()}, "short quotes skipped:", data["checker"]["tooShort"])


if __name__ == "__main__":
    main()
