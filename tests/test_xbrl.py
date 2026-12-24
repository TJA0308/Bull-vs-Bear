import json
from datetime import date, timedelta
from decimal import Decimal

import pytest

import xbrl
from xbrl import (Fact, check_debate, check_figure, controls, current_values, dollar_figures,
                  fiscal_year_end, format_report, is_comparison, looks_supported, matches,
                  nudged, parse_facts, period_kind, prose_figure_values, tolerance)

YEAR_END = date(2026, 9, 26)

# A tiny inline-XBRL filing: the same shapes the SEC's real ones use, cut down.
HTML = """
<html><body>
<ix:header><ix:resources>
  <xbrli:context id="c-cur"><xbrli:entity><xbrli:identifier scheme="x">1</xbrli:identifier></xbrli:entity>
    <xbrli:period><xbrli:startDate>2025-09-28</xbrli:startDate><xbrli:endDate>2026-09-26</xbrli:endDate></xbrli:period></xbrli:context>
  <xbrli:context id="c-prior"><xbrli:entity><xbrli:identifier scheme="x">1</xbrli:identifier></xbrli:entity>
    <xbrli:period><xbrli:startDate>2024-09-29</xbrli:startDate><xbrli:endDate>2025-09-27</xbrli:endDate></xbrli:period></xbrli:context>
  <xbrli:context id="c-seg"><xbrli:entity><xbrli:identifier scheme="x">1</xbrli:identifier>
    <xbrli:segment><xbrldi:explicitMember dimension="a:b">a:Services</xbrldi:explicitMember></xbrli:segment></xbrli:entity>
    <xbrli:period><xbrli:startDate>2025-09-28</xbrli:startDate><xbrli:endDate>2026-09-26</xbrli:endDate></xbrli:period></xbrli:context>
  <xbrli:context id="c-now"><xbrli:entity><xbrli:identifier scheme="x">1</xbrli:identifier></xbrli:entity>
    <xbrli:period><xbrli:instant>2026-09-26</xbrli:instant></xbrli:period></xbrli:context>
  <xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>
  <xbrli:unit id="shares"><xbrli:measure>xbrli:shares</xbrli:measure></xbrli:unit>
  <xbrli:unit id="eps"><xbrli:divide><xbrli:unitNumerator><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unitNumerator>
    <xbrli:unitDenominator><xbrli:measure>xbrli:shares</xbrli:measure></xbrli:unitDenominator></xbrli:divide></xbrli:unit>
</ix:resources></ix:header>
<table>
 <tr><td>Net sales</td>
  <td><ix:nonFraction unitRef="usd" contextRef="c-cur" decimals="-6" name="us-gaap:Revenues" format="ixt:num-dot-decimal" scale="6">478,813</ix:nonFraction></td>
  <td><ix:nonFraction unitRef="usd" contextRef="c-prior" decimals="-6" name="us-gaap:Revenues" scale="6">416,161</ix:nonFraction></td></tr>
 <tr><td>Services</td>
  <td><ix:nonFraction unitRef="usd" contextRef="c-seg" decimals="-6" name="us-gaap:Revenues" scale="6">123,301</ix:nonFraction></td></tr>
 <tr><td>Loss</td>
  <td>(<ix:nonFraction unitRef="usd" contextRef="c-cur" name="us-gaap:NetIncomeLoss" scale="6" sign="-">1,250</ix:nonFraction>)</td></tr>
 <tr><td>Nothing</td>
  <td><ix:nonFraction unitRef="usd" contextRef="c-cur" name="us-gaap:Other" format="ixt:fixed-zero" scale="6">&#8212;</ix:nonFraction></td></tr>
 <tr><td>Cash</td>
  <td><ix:nonFraction unitRef="usd" contextRef="c-now" name="us-gaap:Cash" scale="9">136.9</ix:nonFraction></td></tr>
 <tr><td>Revenues again, in a note</td>
  <td><ix:nonFraction unitRef="usd" contextRef="c-cur" name="us-gaap:Revenues" scale="6">478,813</ix:nonFraction></td></tr>
 <tr><td>Per share</td>
  <td><ix:nonFraction unitRef="eps" contextRef="c-cur" name="us-gaap:EarningsPerShareBasic">8.14</ix:nonFraction></td></tr>
 <tr><td>Shares</td>
  <td><ix:nonFraction unitRef="shares" contextRef="c-cur" name="us-gaap:Shares" scale="3">14,532,182</ix:nonFraction></td></tr>
 <tr><td>Orphan</td>
  <td><ix:nonFraction unitRef="usd" contextRef="c-missing" name="us-gaap:Orphan">5</ix:nonFraction></td></tr>
 <tr><td>Not a number</td>
  <td><ix:nonFraction unitRef="usd" contextRef="c-cur" name="us-gaap:Words">none</ix:nonFraction></td></tr>
</table></body></html>
"""


def fact(concept, value, end, start=None):
    return Fact(concept, Decimal(value), start, end)


def annual(concept, value, year_end=YEAR_END):
    """A full-year fact ending on year_end (a 52-week year)."""
    return fact(concept, value, year_end, year_end - timedelta(days=364))


# --- parse_facts -----------------------------------------------------------

def test_parse_reads_value_scale_and_period():
    facts = parse_facts(HTML)
    revenue = [f for f in facts if f.concept == "us-gaap:Revenues" and f.end == date(2026, 9, 26) and f.start]
    assert Decimal("478813000000") in {f.value for f in revenue}
    assert Decimal("416161000000") in {f.value for f in parse_facts(HTML) if f.end == date(2025, 9, 27)}


def test_parse_applies_sign_and_zero_dash_and_decimal_scale():
    by_concept = {f.concept: f.value for f in parse_facts(HTML)}
    assert by_concept["us-gaap:NetIncomeLoss"] == Decimal("-1250000000")
    assert by_concept["us-gaap:Other"] == 0
    assert by_concept["us-gaap:Cash"] == Decimal("136900000000")  # 136.9 x 10^9, exact


def test_parse_keeps_only_plain_usd_and_drops_what_it_cannot_place():
    concepts = {f.concept for f in parse_facts(HTML)}
    assert "us-gaap:EarningsPerShareBasic" not in concepts  # dollars per share, not dollars
    assert "us-gaap:Shares" not in concepts
    assert "us-gaap:Orphan" not in concepts  # its context is not defined
    assert "us-gaap:Words" not in concepts  # "none" is not a number


def test_parse_drops_exact_duplicates_but_keeps_other_periods():
    revenues = [f for f in parse_facts(HTML) if f.concept == "us-gaap:Revenues"]
    # current (shown twice in the page), prior, and the segment: segment shares the
    # current-year period but has a different value
    assert len(revenues) == 3


def test_a_filing_with_no_xbrl_gives_no_facts():
    assert parse_facts("<html><body>Net sales were $5 billion.</body></html>") == []


def test_commadecimal_numbers_are_read_the_european_way():
    html = ('<xbrli:context id="c"><xbrli:period><xbrli:startDate>2025-01-01</xbrli:startDate>'
            '<xbrli:endDate>2025-12-31</xbrli:endDate></xbrli:period></xbrli:context>'
            '<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>'
            '<ix:nonFraction unitRef="usd" contextRef="c" name="n" format="ixt:num-comma-decimal" scale="6">1.234,5</ix:nonFraction>')
    assert parse_facts(html)[0].value == Decimal("1234500000")


# --- fiscal year and periods ----------------------------------------------

def test_fiscal_year_end_is_the_latest_year_that_appears_often():
    many = [Fact(f"c{i}", Decimal(i), date(2025, 9, 28), date(2026, 9, 26)) for i in range(12)]
    prior = [Fact(f"p{i}", Decimal(i), date(2024, 9, 29), date(2025, 9, 27)) for i in range(12)]
    stray = [Fact("s", Decimal(1), date(2027, 1, 1), date(2026, 1, 2))]  # one fact only: ignored
    assert fiscal_year_end(many + prior + stray) == date(2026, 9, 26)


def test_fiscal_year_end_needs_full_year_facts():
    quarter = [Fact("q", Decimal(1), date(2026, 7, 1), date(2026, 9, 26)) for _ in range(30)]
    with pytest.raises(ValueError, match="inline-XBRL"):
        fiscal_year_end(quarter)


@pytest.mark.parametrize("start,end,expected", [
    (date(2025, 9, 28), date(2026, 9, 26), "current"),
    (None, date(2026, 9, 26), "current"),          # a balance at year end
    (date(2025, 9, 28), date(2026, 9, 29), "current"),  # a few days of slack
    (date(2024, 9, 29), date(2025, 9, 27), "prior"),  # a 52-week year ago
    (None, date(2025, 9, 27), "prior"),
    (date(2023, 10, 1), date(2024, 9, 28), "prior"),  # two years ago
    (date(2026, 6, 29), date(2026, 9, 26), "other"),  # one quarter
    (None, date(2026, 12, 15), "other"),              # a date after year end
    (None, date(2026, 3, 1), "other"),                # a mid-year date
])
def test_period_kind(start, end, expected):
    assert period_kind(Fact("x", Decimal(1), start, end), YEAR_END) == expected


# --- reading dollar figures ------------------------------------------------

def test_figures_get_exact_values_and_the_digits_shown():
    fig = dollar_figures("Net sales rose to $478.8 billion and Services to $123.3 billion.")
    assert [f.value for f in fig] == [Decimal("478800000000"), Decimal("123300000000")]
    assert [f.digits for f in fig] == [4, 4]
    assert [f.decimals for f in fig] == [1, 1]


@pytest.mark.parametrize("text,value,digits", [
    ("$1,200 million", "1200000000", 4),
    ("$300 million", "300000000", 3),
    ("$2 billion", "2000000000", 1),
    ("$1.5bn", "1500000000", 2),
    ("$5M", "5000000", 1),
    ("$0.5 billion", "500000000", 1),
    ("$1.2 trillion", "1200000000000", 2),
])
def test_figure_formats(text, value, digits):
    (fig,) = dollar_figures(text)
    assert fig.value == Decimal(value) and fig.digits == digits


def test_amounts_without_a_scale_word_are_ignored():
    # A bare "$25" might be a share price or a fee: not enough to check.
    assert dollar_figures("The stock closed at $25 and EPS was $8.14.") == []
    assert dollar_figures("He paid $5 more, 5 million shares, 12% growth") == []


def test_the_scale_must_be_a_whole_word():
    assert dollar_figures("$5 bonds and $7 mmm") == []


def test_tolerance_is_half_the_last_digit():
    (fig,) = dollar_figures("$478.8 billion")
    assert tolerance(fig) == Decimal("50000000")  # half of 0.1 billion
    (fig,) = dollar_figures("$7,500 million")
    assert tolerance(fig) == Decimal("500000")


def test_a_figure_matches_a_rounded_fact_but_not_a_neighbour():
    (fig,) = dollar_figures("$478.8 billion")
    assert matches(fig, fact("r", "478813000000", YEAR_END))
    assert matches(fig, fact("r", "478750000000", YEAR_END))  # exactly on the edge
    assert not matches(fig, fact("r", "478851000000", YEAR_END))
    assert not matches(fig, fact("r", "487800000000", YEAR_END))  # digits swapped


def test_a_loss_matches_on_its_size():
    (fig,) = dollar_figures("a net loss of $1.2 billion")
    assert not matches(fig, fact("n", "-1260000000", YEAR_END))
    assert matches(fig, fact("n", "-1200000000", YEAR_END))


def test_is_comparison_spots_an_earlier_value():
    text = "Cash fell from $7.61 billion to $5.43 billion, up from $3 billion."
    first, second, third = dollar_figures(text)
    assert is_comparison(text, first)
    assert not is_comparison(text, second)  # "to $5.43" is the new value
    assert is_comparison(text, third)


# --- the check -------------------------------------------------------------

FACTS = [
    annual("Revenues", "478813000000", YEAR_END),
    fact("Revenues", "416161000000", date(2025, 9, 27), date(2024, 9, 29)),
    fact("BridgeCommitment", "42200000000", date(2026, 1, 20)),
]


def status(text, prose=frozenset(), facts=FACTS):
    (fig,) = dollar_figures(text)
    return check_figure(fig, facts, YEAR_END, prose, is_comparison(text, fig))


def test_a_current_year_fact_is_the_best_answer():
    result = status("Net sales were $478.8 billion")
    assert result["status"] == "tagged_current" and result["concepts"] == ["Revenues"]


def test_prose_beats_an_earlier_year_tag_found_by_luck():
    prose = {Decimal("416200000000")}
    assert status("sales of $416.2 billion", prose)["status"] == "in_prose"
    assert status("sales of $416.2 billion")["status"] == "tagged_prior"


def test_prior_year_after_from_is_marked_as_a_comparison():
    result = status("sales rose from $416.2 billion")
    assert result["status"] == "tagged_prior" and result["comparison"] is True
    assert status("sales were $416.2 billion")["comparison"] is False


def test_a_fact_with_another_period_is_its_own_status():
    assert status("a $42.2 billion bridge")["status"] == "tagged_other"


def test_a_figure_nobody_states_is_not_found():
    result = status("free cash flow of $14.9 billion")
    assert result["status"] == "not_found" and result["concepts"] == []


def test_a_tagged_current_match_beats_prose_and_other_matches():
    facts = FACTS + [fact("Other", "478800000000", date(2026, 3, 1))]
    prose = {Decimal("478800000000")}
    assert status("sales of $478.8 billion", prose, facts)["status"] == "tagged_current"


def test_prose_values_are_read_from_the_filing_text():
    assert prose_figure_values("We repurchased $85.8 billion and paid $15.7 billion.") == {
        Decimal("85800000000"), Decimal("15700000000")}
    assert prose_figure_values("No dollars with a scale here: $25") == set()


# --- checking a whole debate ----------------------------------------------

DEBATE = {"rounds": [
    {"round": 1,
     "bull": {"argument": "Net sales reached $478.8 billion, up from $416.2 billion.",
              "claims": [{"claim": "Capex plans of $7.5 billion.", "quote": "x"}]},
     "bear": {"argument": "Margins are thin and nothing here has a dollar sign.", "claims": []}},
    {"round": 2, "bull": None,
     "bear": {"argument": "A $42.2 billion bridge adds risk.", "claims": []}},
]}


def test_check_debate_covers_arguments_and_claims_in_order():
    results = check_debate(DEBATE, FACTS, YEAR_END)
    assert [(r["side"], r["round"], r["where"], r["figure"], r["status"]) for r in results] == [
        ("bull", 1, "argument", "$478.8 billion", "tagged_current"),
        ("bull", 1, "argument", "$416.2 billion", "tagged_prior"),
        ("bull", 1, "claim", "$7.5 billion", "not_found"),
        ("bear", 2, "argument", "$42.2 billion", "tagged_other"),
    ]


def test_results_say_where_the_figure_sits_in_the_text():
    results = check_debate(DEBATE, FACTS, YEAR_END)
    text = DEBATE["rounds"][0]["bull"]["argument"]
    first = results[0]
    assert text[first["start"]:first["end"]] == "$478.8 billion"


def test_claim_results_say_which_claim_they_came_from():
    debate = {"rounds": [{"round": 1, "bull": {"argument": "none", "claims": [
        {"claim": "First has no figure."}, {"claim": "Second has $478.8 billion."}]}}]}
    (result,) = check_debate(debate, FACTS, YEAR_END)
    assert (result["where"], result["index"]) == ("claim", 1)


def test_only_unsupported_figures_keep_their_words():
    results = check_debate(DEBATE, FACTS, YEAR_END)
    assert "context" not in results[0]
    assert "$416.2 billion" in results[1]["context"]
    assert results[1]["comparison"] is True


def test_check_debate_with_no_figures_is_empty():
    assert check_debate({"rounds": [{"round": 1, "bull": {"argument": "none", "claims": []}}]},
                        FACTS, YEAR_END) == []


def test_summarize_counts_every_status():
    s = xbrl.summarize(check_debate(DEBATE, FACTS, YEAR_END))
    assert s == {"figures": 4, "tagged_current": 1, "in_prose": 0, "tagged_prior": 1,
                 "tagged_other": 1, "not_found": 1}


# --- the controls ----------------------------------------------------------

def test_looks_supported_uses_current_year_values_and_prose():
    values = current_values(FACTS, YEAR_END)
    assert values == [Decimal("478813000000")]  # only the fiscal year's
    (fig,) = dollar_figures("$478.8 billion")
    assert looks_supported(fig, values, frozenset())
    (miss,) = dollar_figures("$478.9 billion")
    assert not looks_supported(miss, values, frozenset())
    assert looks_supported(miss, values, {Decimal("478900000000")})
    assert not looks_supported(fig, [], frozenset())


def test_nudged_moves_the_last_shown_digit():
    (fig,) = dollar_figures("$85.8 billion")
    assert sorted(n.value for n in nudged(fig)) == [Decimal("85700000000"), Decimal("85900000000")]
    (fig,) = dollar_figures("$7,500 million")
    assert sorted(n.value for n in nudged(fig)) == [Decimal("7499000000"), Decimal("7501000000")]


def test_a_nudged_figure_is_not_found_but_a_wrong_company_may_collide():
    mine = (current_values(FACTS, YEAR_END), frozenset())
    other = ([Decimal("478800000000")], frozenset())  # another company, same number by luck
    (fig,) = dollar_figures("$478.8 billion")
    out = controls({"AAA": mine, "BBB": other}, {"AAA": [fig], "BBB": []})
    cell = out["4+"]
    assert cell["off_by_one"] == [0, 2]      # 478.7 and 478.9 find nothing
    assert cell["wrong_company"] == [1, 1]   # the lucky collision is counted
    assert out["3"]["wrong_company"] == [0, 0]


def test_digit_buckets():
    assert [xbrl.digit_bucket(n) for n in (1, 2, 3, 4, 6)] == ["1-2", "1-2", "3", "4+", "4+"]


# --- the whole thing, offline ---------------------------------------------

def test_run_checks_a_saved_debate_against_its_cached_filing(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data" / "raw").mkdir(parents=True)
    (tmp_path / "debates").mkdir()
    # Reuse the mini filing, with enough annual facts for the year-end rule and a prose sentence.
    extra = "".join(
        f'<ix:nonFraction unitRef="usd" contextRef="c-cur" name="us-gaap:F{i}" scale="6">{i}</ix:nonFraction>'
        for i in range(1, 12))
    html = HTML.replace("</body>", extra + "<p>We repurchased $85.8 billion of stock.</p></body>")
    (tmp_path / "data" / "raw" / "TEST_0001-26-000001.html").write_text(html, encoding="utf-8")
    debate = {"ticker": "TEST", "filing": {"accession": "0001-26-000001"}, "rounds": [
        {"round": 1, "bull": {"argument": "Sales were $478.8 billion and buybacks $85.8 billion.",
                              "claims": []},
         "bear": {"argument": "A $14.9 billion free cash flow.", "claims": []}}]}
    (tmp_path / "debates" / "TEST.json").write_text(json.dumps(debate), encoding="utf-8")

    report = xbrl.run()
    company = report["per_company"]["TEST"]
    assert company["fiscal_year_end"] == "2026-09-26"
    assert [r["status"] for r in company["results"]] == ["tagged_current", "in_prose", "not_found"]
    assert report["overall"]["figures"] == 3
    assert set(report["controls"]) == {"1-2", "3", "4+"}
    text = format_report(report)
    assert "3 dollar figures in 1 debates" in text and "not found" in text
    json.dumps(report)  # must be saveable


def test_the_saved_report_is_consistent_with_itself():
    """Guards the committed results/xbrl_check.json against hand edits and drift."""
    import os
    if not os.path.exists(xbrl.RESULTS_PATH):
        pytest.skip("no saved report")
    with open(xbrl.RESULTS_PATH, encoding="utf-8") as f:
        report = json.load(f)
    every = [r for c in report["per_company"].values() for r in c["results"]]
    assert xbrl.summarize(every) == report["overall"]
    for bucket in xbrl.BUCKETS:
        inside = [r for r in every if xbrl.digit_bucket(r["digits"]) == bucket]
        assert xbrl.summarize(inside) == report["by_digits"][bucket]
    for r in every:
        assert r["status"] in xbrl.STATUSES
        assert ("context" in r) == (r["status"] not in xbrl.SUPPORTED)


def test_a_debate_with_no_dollar_figures_still_reports(tmp_path, monkeypatch):
    """Alphabet's real debate wrote none: the report must not divide by zero."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data" / "raw").mkdir(parents=True)
    (tmp_path / "debates").mkdir()
    extra = "".join(
        f'<ix:nonFraction unitRef="usd" contextRef="c-cur" name="us-gaap:F{i}" scale="6">{i}</ix:nonFraction>'
        for i in range(1, 12))
    (tmp_path / "data" / "raw" / "TEST_0001-26-000001.html").write_text(
        HTML.replace("</body>", extra + "</body>"), encoding="utf-8")
    debate = {"ticker": "TEST", "filing": {"accession": "0001-26-000001"},
              "rounds": [{"round": 1, "bull": {"argument": "Only words.", "claims": []}, "bear": None}]}
    (tmp_path / "debates" / "TEST.json").write_text(json.dumps(debate), encoding="utf-8")
    report = xbrl.run()
    assert report["overall"]["figures"] == 0
    assert "0 dollar figures in 0 debates" in format_report(report)
