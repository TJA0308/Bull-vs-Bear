"""Check the dollar figures a debater wrote against the filing's XBRL facts.

The quote checker (citations.py) only covers the QUOTES. The words around them,
the argument and each claim, are written by the model with nothing checking
their numbers: "Net sales rose to $478.8 billion" is just a sentence.

Every 10-K on EDGAR is inline XBRL: each number in the financial statements is
tagged in the HTML with its concept, period, unit and scale. We read those tags
out of the SAME cached document the agents read (no extra network call, no
chance of mixing in a restated or newer filing) and ask, for each "$X billion"
a debater wrote: does a fact with that value exist?

Plain Python, NOT an LLM, like citations.py. Tests are in tests/test_xbrl.py.

What the answer means, and does not:
  * "Found" means a USD fact with that value, to the digits the debater wrote,
    exists for the fiscal year being debated, or the filing's own prose states
    that dollar amount. It does NOT prove the debater used the right fact: a
    figure with few digits can land on an unrelated one by luck. The controls
    at the bottom measure how often, and the real rate is read against them.
  * "Not found" does NOT mean wrong. The figure may be a sum, a forecast or a
    non-GAAP measure such as free cash flow, which each company defines itself.
  * Percentages and growth rates are not checked, only dollar amounts with a
    scale word ("$12.5 billion", "$300 million").
"""
import glob
import json
import os
import re
import sys
from bisect import bisect_left
from collections import Counter, namedtuple
from datetime import date
from decimal import Decimal, InvalidOperation

RESULTS_PATH = os.path.join("results", "xbrl_check.json")

# --- reading the tagged facts ---------------------------------------------

Fact = namedtuple("Fact", "concept value start end")  # start is None for a point in time

# Prefixes are usually xbrli:/ix: but are only a convention, so make them optional.
CONTEXT = re.compile(r'<(?:\w+:)?context\b[^>]*?\bid="([^"]+)"[^>]*>(.*?)</(?:\w+:)?context>', re.I | re.S)
UNIT = re.compile(r'<(?:\w+:)?unit\b[^>]*?\bid="([^"]+)"[^>]*>(.*?)</(?:\w+:)?unit>', re.I | re.S)
FACT = re.compile(r"<ix:nonFraction\b([^>]*)>(.*?)</ix:nonFraction>", re.I | re.S)
ATTR = re.compile(r'([\w:.-]+)\s*=\s*"([^"]*)"')
TAG = re.compile(r"<[^>]+>")
ANNUAL_DAYS = range(330, 400)  # a 52/53-week year is 364 or 371 days


def _iso(tag, body):
    m = re.search(rf"<(?:\w+:)?{tag}>\s*(\d{{4}}-\d{{2}}-\d{{2}})\s*<", body, re.I)
    return date.fromisoformat(m.group(1)) if m else None


def _read_contexts(html):
    """context id -> (start, end). start is None for a point in time."""
    return {cid: (_iso("startDate", body), _iso("endDate", body) or _iso("instant", body))
            for cid, body in CONTEXT.findall(html)}


def _usd_units(html):
    """ids of units that are plain US dollars (not dollars per share, not shares)."""
    return {uid for uid, body in UNIT.findall(html)
            if re.fullmatch(r"\s*<(?:\w+:)?measure>\s*iso4217:USD\s*</(?:\w+:)?measure>\s*", body, re.I)}


def _number(text, attrs):
    """The tagged value as an exact Decimal, or None if it is not a plain number."""
    fmt = attrs.get("format", "").lower()
    cleaned = re.sub(r"\s|&#160;|&nbsp;", "", TAG.sub("", text))
    if "zerodash" in fmt or "fixed-zero" in fmt:
        number = Decimal(0)  # the page shows a dash for zero
    else:
        if "comma-decimal" in fmt or "commadecimal" in fmt:  # the SEC spells it both ways
            cleaned = cleaned.replace(".", "").replace(",", ".")
        try:
            number = Decimal(cleaned.replace(",", ""))
        except InvalidOperation:
            return None
    number *= Decimal(10) ** int(attrs.get("scale", "0") or 0)
    return -number if attrs.get("sign") == "-" else number


def parse_facts(html):
    """All USD facts in an inline-XBRL filing, de-duplicated."""
    contexts = _read_contexts(html)
    usd = _usd_units(html)
    facts, seen = [], set()
    for raw_attrs, inner in FACT.findall(html):
        attrs = dict(ATTR.findall(raw_attrs))
        if attrs.get("unitRef") not in usd or attrs.get("contextRef") not in contexts:
            continue
        value = _number(inner, attrs)
        if value is None:
            continue
        start, end = contexts[attrs["contextRef"]]
        fact = Fact(attrs.get("name", ""), value, start, end)
        if fact not in seen:  # the same number is often tagged in several tables
            seen.add(fact)
            facts.append(fact)
    return facts


def fiscal_year_end(facts, min_facts=10):
    """The end date of the year this 10-K is about.

    The latest end date of a full-year fact that appears often enough not to be
    a stray one (the current year is in every statement and note).
    """
    ends = Counter(f.end for f in facts
                   if f.start and f.end and (f.end - f.start).days in ANNUAL_DAYS)
    common = [d for d, n in ends.items() if n >= min_facts]
    if not common:
        raise ValueError("no full-year facts found: not an inline-XBRL annual report?")
    return max(common)


def period_kind(fact, year_end):
    """'current' = the fiscal year of the filing, 'prior' = an earlier year, else 'other'."""
    if fact.end is None:
        return "other"
    if fact.start and (fact.end - fact.start).days not in ANNUAL_DAYS:
        return "other"  # a quarter or a stub period
    if abs((fact.end - year_end).days) <= 7:
        return "current"
    for years in (1, 2, 3):
        if abs((year_end - fact.end).days - 365 * years) <= 10:
            return "prior"
    return "other"


# --- reading the dollar figures a debater wrote ---------------------------

# digits = how many digits the writer showed: "$85.8 billion" is 3, "$2 billion" is 1.
Figure = namedtuple("Figure", "raw value decimals digits scale start")

SCALES = {"thousand": 10**3, "k": 10**3, "million": 10**6, "mm": 10**6, "m": 10**6,
          "billion": 10**9, "bn": 10**9, "b": 10**9, "trillion": 10**12, "t": 10**12}
# A scale word is required: a bare "$25" could be a share price, a fee, anything.
FIGURE = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)\s?(trillion|billion|million|thousand|bn|mm|[tbmk])\b", re.I)
# "up from $5.1 billion", "versus $3 billion": the writer points at an earlier value.
COMPARISON = re.compile(r"\b(from|versus|vs\.?|than|against|compared (?:to|with)|prior|previous(?:ly)?)\b[^.;$]{0,25}$", re.I)


def dollar_figures(text):
    """Every '$X <scale>' in a text, as exact dollar values with the digits shown."""
    figures = []
    for m in FIGURE.finditer(text):
        shown = m.group(1).replace(",", "")
        decimals = len(shown.split(".")[1]) if "." in shown else 0
        scale = SCALES[m.group(2).lower()]
        digits = len(shown.replace(".", "").lstrip("0"))
        figures.append(Figure(m.group(0), Decimal(shown) * scale, decimals, digits, scale, m.start()))
    return figures


def is_comparison(text, figure):
    """True when the words just before the figure introduce an earlier value."""
    return bool(COMPARISON.search(text[max(0, figure.start - 40):figure.start]))


def tolerance(figure):
    """Half of the last digit shown: the most a rounded figure can be off."""
    return Decimal("0.5") * Decimal(10) ** -figure.decimals * figure.scale


def matches(figure, fact):
    return abs(abs(fact.value) - figure.value) <= tolerance(figure)


# --- the check -------------------------------------------------------------

STATUSES = ("tagged_current", "in_prose", "tagged_prior", "tagged_other", "not_found")
SUPPORTED = ("tagged_current", "in_prose")  # the first two: nothing more to look at


def check_figure(figure, facts, year_end, prose_values=frozenset(), comparison=False):
    """Classify one figure by the best place its value is found.

    tagged_current: a fact for the fiscal year of the filing has this value.
    in_prose:       the filing itself writes this dollar amount in its text.
    tagged_prior:   only an earlier year's fact has it. Fine after "up from $X"
                    (`comparison` is True); a stale number anywhere else.
    tagged_other:   only a fact with another period has it: a quarter, a one-off
                    event, a commitment as of some date.
    not_found:      none of the above. Not the same as wrong: it may be a sum, a
                    forecast or a non-GAAP figure like free cash flow.

    Prose outranks an earlier-year tag because the agents read the prose: a
    figure the text states is far more likely copied from it than matched to
    an unrelated old fact by luck.
    """
    by_kind = {"current": [], "prior": [], "other": []}
    for fact in facts:
        if matches(figure, fact):
            by_kind[period_kind(fact, year_end)].append(fact)
    if by_kind["current"]:
        status, shown = "tagged_current", by_kind["current"]
    elif figure.value in prose_values:
        status, shown = "in_prose", []
    elif by_kind["prior"]:
        status, shown = "tagged_prior", by_kind["prior"]
    elif by_kind["other"]:
        status, shown = "tagged_other", by_kind["other"]
    else:
        status, shown = "not_found", []
    return {"figure": figure.raw, "digits": figure.digits, "status": status,
            "comparison": comparison, "concepts": sorted({f.concept.split(":")[-1] for f in shown})[:3]}


def prose_figure_values(filing_text):
    """The exact dollar values of every '$X <scale>' the filing itself writes in prose."""
    return {f.value for f in dollar_figures(filing_text)}


def debate_texts(debate):
    """(side, round, where, index, text) for every piece of free text a debater wrote.

    `where` is "argument" or "claim"; `index` is the claim's position (0 for an argument).
    """
    for rnd in debate["rounds"]:
        for side in ("bull", "bear"):
            turn = rnd.get(side)
            if not turn:
                continue
            yield side, rnd["round"], "argument", 0, turn["argument"]
            for i, claim in enumerate(turn.get("claims", [])):
                yield side, rnd["round"], "claim", i, claim["claim"]


def check_debate(debate, facts, year_end, prose_values=frozenset()):
    """One result per dollar figure in the debate's arguments and claims."""
    results = []
    for side, rnd, where, index, text in debate_texts(debate):
        for figure in dollar_figures(text):
            result = check_figure(figure, facts, year_end, prose_values, is_comparison(text, figure))
            result["start"], result["end"] = figure.start, figure.start + len(figure.raw)
            if result["status"] not in SUPPORTED:  # keep the words, so a person can judge it
                result["context"] = text[max(0, figure.start - 70):result["end"] + 40]
            results.append({"side": side, "round": rnd, "where": where, "index": index, **result})
    return results


def summarize(results):
    counts = Counter(r["status"] for r in results)
    return {"figures": len(results), **{s: counts.get(s, 0) for s in STATUSES}}


# --- controls: how often does a WRONG figure still look supported? --------
#
# A figure with few digits can land on some fact by luck, so "supported" means
# little unless we know how much luck is worth. Two controls, split by how many
# digits the figure shows, asking the same question as the real check
# (tagged for the fiscal year, or written in the filing's prose):
#   wrong company : the same figures checked against ANOTHER company's filing
#   off by one    : each figure nudged one step in its last digit, same company
# Both should come out "supported" rarely. How rarely is what the real rate is
# judged against.

BUCKETS = ("1-2", "3", "4+")


def digit_bucket(digits):
    return "1-2" if digits <= 2 else "3" if digits == 3 else "4+"


def current_values(facts, year_end):
    """Sorted absolute values of the facts for the fiscal year of the filing."""
    return sorted(abs(f.value) for f in facts if period_kind(f, year_end) == "current")


def looks_supported(figure, values, prose_values):
    """The real check's yes/no, on prepared data: tagged for the year, or in prose."""
    if figure.value in prose_values:
        return True
    low = bisect_left(values, figure.value - tolerance(figure))
    return low < len(values) and values[low] <= figure.value + tolerance(figure)


def nudged(figure):
    """The same figure with its last shown digit one step up and one step down."""
    step = Decimal(10) ** -figure.decimals * figure.scale
    return [figure._replace(value=figure.value + step), figure._replace(value=figure.value - step)]


def controls(filings, figures_by_company):
    """{bucket: {'wrong_company': [looked supported, tried], 'off_by_one': [...]}}.

    `filings` maps ticker -> (sorted current-year values, set of prose values).
    """
    out = {b: {"wrong_company": [0, 0], "off_by_one": [0, 0]} for b in BUCKETS}
    for ticker, figures in figures_by_company.items():
        for figure in figures:
            cell = out[digit_bucket(figure.digits)]
            for other, (values, prose) in filings.items():
                if other != ticker:
                    cell["wrong_company"][0] += looks_supported(figure, values, prose)
                    cell["wrong_company"][1] += 1
            for slipped in nudged(figure):
                cell["off_by_one"][0] += looks_supported(slipped, *filings[ticker])
                cell["off_by_one"][1] += 1
    return out


# --- running it over the saved debates -------------------------------------

def load_html(ticker, filing):
    """The cached 10-K HTML for a saved debate; downloads it if it is not cached."""
    path = os.path.join("data", "raw", f"{ticker}_{filing['accession']}.html")
    if not os.path.exists(path):
        from fetch import get_10k_by_accession, get_cik, get_filing_html
        cik = get_cik(ticker)
        get_filing_html(ticker, cik, get_10k_by_accession(cik, filing["accession"]))
    with open(path, encoding="utf-8") as f:
        return f.read()


def run(paths=None):
    """Check every saved debate, plus the controls. Returns the report dict."""
    from fetch import html_to_text

    paths = paths or sorted(glob.glob(os.path.join("debates", "*.json")))
    per_company, filings, figures_by_company = {}, {}, {}
    for path in paths:
        with open(path, encoding="utf-8") as f:
            debate = json.load(f)
        ticker = debate["ticker"]
        html = load_html(ticker, debate["filing"])
        facts = parse_facts(html)
        year_end = fiscal_year_end(facts)
        prose = prose_figure_values(html_to_text(html))
        results = check_debate(debate, facts, year_end, prose)
        per_company[ticker] = {"accession": debate["filing"]["accession"],
                               "fiscal_year_end": year_end.isoformat(), "facts": len(facts),
                               **summarize(results), "results": results}
        filings[ticker] = (current_values(facts, year_end), prose)
        figures_by_company[ticker] = [fig for *_, text in debate_texts(debate)
                                      for fig in dollar_figures(text)]
        print(f"{ticker}: {len(facts):>5} facts, year end {year_end}, {len(results):>3} figures")

    every = [r for c in per_company.values() for r in c["results"]]
    by_digits = {b: summarize([r for r in every if digit_bucket(r["digits"]) == b]) for b in BUCKETS}
    return {"overall": summarize(every), "by_digits": by_digits,
            "controls": controls(filings, figures_by_company), "per_company": per_company}


def supported_share(summary):
    return (sum(summary[s] for s in SUPPORTED) / summary["figures"]) if summary["figures"] else 0.0


def format_report(report):
    """The result in a few readable lines."""
    o = report["overall"]
    share = lambda n: 100 * n / o["figures"] if o["figures"] else 0
    lines = [f"{o['figures']} dollar figures in {sum(1 for c in report['per_company'].values() if c['figures'])} debates",
             "  tagged for the fiscal year  %4d  %3.0f%%" % (o["tagged_current"], share(o["tagged_current"])),
             "  stated in the filing's text %4d  %3.0f%%" % (o["in_prose"], share(o["in_prose"])),
             "  only an earlier year's tag  %4d  %3.0f%%" % (o["tagged_prior"], share(o["tagged_prior"])),
             "  only another period's tag   %4d  %3.0f%%" % (o["tagged_other"], share(o["tagged_other"])),
             "  not found                   %4d  %3.0f%%" % (o["not_found"], share(o["not_found"])),
             "",
             "found for the year or in the text, against how often a WRONG figure is:",
             "  digits shown   real   wrong company   off by one digit"]
    for b in BUCKETS:
        c = report["controls"][b]
        rate = lambda cell: 100 * cell[0] / cell[1] if cell[1] else 0
        lines.append("  %-12s %4.0f%%   %8.0f%%   %12.0f%%   (%d figures)" % (
            b, 100 * supported_share(report["by_digits"][b]), rate(c["wrong_company"]),
            rate(c["off_by_one"]), report["by_digits"][b]["figures"]))
    return "\n".join(lines)


if __name__ == "__main__":
    # Usage: python xbrl.py            (every debate in debates/, saves results/xbrl_check.json)
    #        python xbrl.py AAPL NVDA  (just these; prints only)
    wanted = [os.path.join("debates", f"{t.upper()}.json") for t in sys.argv[1:]]
    report = run(wanted or None)
    if not wanted:  # a partial run must not overwrite the full report
        os.makedirs("results", exist_ok=True)
        with open(RESULTS_PATH, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(f"saved {RESULTS_PATH}")
    print()
    print(format_report(report))
