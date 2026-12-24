"""The site's judge and noise sections are built from saved results (no API calls)."""
import build_site


def test_judges_summary_matches_phase_b():
    j = build_site.judges_summary()
    assert j["debates"] == 32
    assert j["verdict"] == "judge-driven"
    assert j["shiftPoints"] >= j["bigRule"]
    assert set(j["setups"]) == {"base", "bearFirst"}
    first, second = j["setups"]["base"]["first"], j["setups"]["base"]["second"]
    assert sum(first["counts"].values()) == first["judgments"] == 48
    assert second["counts"]["bear"] < first["counts"]["bear"]


def test_extra_judges_are_optional_and_shaped_like_the_others(tmp_path, monkeypatch):
    import json
    import bias
    first = bias.load_results(bias.CHRONO_PATH)
    # no results file for the extra judge: nothing is added, Phase B output is unchanged
    assert build_site.extra_judges_summary(first) == [] or all("model" in e for e in build_site.extra_judges_summary(first))
    # a fake extra judge that calls every judgment a bull win
    fake = {v: {t: [{"winner": "bull", "margin": 3, "scores": r["scores"]} for r in runs]
                for t, runs in by.items()} for v, by in first.items()}
    path = tmp_path / "chrono_fake.json"
    path.write_text(json.dumps(fake), encoding="utf-8")
    monkeypatch.setattr(build_site, "EXTRA_JUDGES", ["fake-judge"])
    monkeypatch.setattr(bias, "chrono_path", lambda m=None: str(path) if m == "fake-judge" else bias.CHRONO_PATH)
    extra = build_site.extra_judges_summary(first)
    assert len(extra) == 1 and extra[0]["model"] == "fake-judge"
    assert extra[0]["bearShare"] == 0 and extra[0]["verdict"] == "judge-driven"
    assert extra[0]["debates"] == 32 and set(extra[0]["setups"]) == {"base", "bearFirst"}
    assert build_site.judges_summary()["extra"][0]["model"] == "fake-judge"


def test_noise_summary_reports_unreadable_input_test():
    n = build_site.noise_summary()
    assert n["debates"] == 16
    assert n["verdict"] == "too noisy to read"
    assert n["noiseGap"] >= n["noiseLimit"]
    assert set(n["conditions"]) == {"original", "rerun", "balanced"}
    assert set(n["perCompany"]) and all(set(v) == {"original", "rerun"} for v in n["perCompany"].values())


def test_repeats_summary_matches_phase_d():
    r = build_site.repeats_summary()
    assert r["nFull"] == 5 and r["nBalanced"] == 5
    assert r["edge"] == "bear edge confirmed"
    assert r["input"] == "not input-driven"
    assert r["fullMean"] + r["fullHalf"] < 0
    assert abs(r["effect"]) + r["effectHalf"] < r["effectPoints"]


def test_a_missing_cached_filing_is_downloaded_by_its_saved_accession_not_the_latest(tmp_path, monkeypatch):
    """After a company files a new 10-K, the saved debate's older one must still be fetchable."""
    asked = {}
    monkeypatch.setattr(build_site, "get_cik", lambda t: "0000000001")
    monkeypatch.setattr(build_site, "get_10k_by_accession",
                        lambda cik, acc: asked.setdefault("filing", {"accession": acc, "document": "old.htm", "date": "d"}))
    monkeypatch.setattr(build_site, "get_filing_html", lambda t, cik, filing: asked.setdefault("html_for", filing["accession"]))
    build_site.download_saved_filing("ZZZ", "0001-26-000001")
    assert asked["html_for"] == "0001-26-000001"


# --- the dollar-figure check on the page (xbrl.py results) -------------------

def _debate_and_report(accession="0001-26-000001"):
    debate = {"ticker": "TEST", "filing": {"accession": accession, "date": "2026-01-01"}, "model": "m", "bull_first": True,
              "citations": {}, "judge": {}, "usage": {},
              "rounds": [{"round": 1,
                          "bull": {"argument": "Sales were $478.8 billion.",
                                   "claims": [{"claim": "Capex of $7.5 billion.", "quote": "q", "verified": True, "score": 100.0}]},
                          "bear": {"argument": "No figures here.", "claims": []}}]}
    results = [
        {"side": "bull", "round": 1, "where": "argument", "index": 0, "figure": "$478.8 billion", "digits": 4,
         "status": "tagged_current", "comparison": False, "concepts": ["Revenues"], "start": 11, "end": 25},
        {"side": "bull", "round": 1, "where": "claim", "index": 0, "figure": "$7.5 billion", "digits": 2,
         "status": "not_found", "comparison": False, "concepts": [], "start": 9, "end": 21, "context": "Capex of $7.5 billion."},
    ]
    report = {"per_company": {"TEST": {"accession": accession, "results": results}}}
    return debate, report


def test_figure_marks_say_where_each_figure_sits_and_what_was_found(monkeypatch):
    monkeypatch.setattr(build_site, "locate", lambda *a: None)
    debate, report = _debate_and_report()
    slim = build_site.slim_debate(debate, report)
    bull = slim["rounds"][0]["bull"]
    assert bull["figs"] == [{"s": 11, "e": 25, "k": "tagged_current", "p": False, "c": ["Revenues"]}]
    assert bull["argument"][11:25] == "$478.8 billion"
    assert bull["claims"][0]["figs"][0]["k"] == "not_found"
    assert "figs" not in slim["rounds"][0]["bear"]  # nothing to underline


def test_a_report_for_another_filing_marks_nothing(monkeypatch):
    monkeypatch.setattr(build_site, "locate", lambda *a: None)
    debate, report = _debate_and_report()
    debate["filing"]["accession"] = "0002-26-000002"  # the debate was regenerated from a newer 10-K
    assert build_site.figure_marks(report, debate) == {}


def test_a_report_whose_positions_no_longer_fit_the_text_marks_nothing(monkeypatch):
    monkeypatch.setattr(build_site, "locate", lambda *a: None)
    debate, report = _debate_and_report()
    debate["rounds"][0]["bull"]["argument"] = "Net sales were $478.8 billion."  # text edited after the check
    assert build_site.figure_marks(report, debate) == {}
    assert "figs" not in build_site.slim_debate(debate, report)["rounds"][0]["bull"]


def test_an_older_report_without_claim_positions_is_ignored_not_a_crash(monkeypatch):
    debate, report = _debate_and_report()
    for r in report["per_company"]["TEST"]["results"]:
        del r["index"]
    assert build_site.figure_marks(report, debate) == {}


def test_no_report_means_no_marks_and_no_card():
    debate, _ = _debate_and_report()
    assert build_site.figure_marks(None, debate) == {}
    assert build_site.xbrl_summary(None) is None


def test_xbrl_summary_matches_the_saved_report():
    report = build_site.load_xbrl_report()
    if report is None:
        return  # never run: the page just hides the card
    s = build_site.xbrl_summary(report)
    assert s["figures"] == sum(s["counts"].values()) == report["overall"]["figures"]
    assert [row["digits"] for row in s["byDigits"]] == ["1-2", "3", "4+"]
    assert sum(row["figures"] for row in s["byDigits"]) == s["figures"]
    assert 0 <= s["afterFrom"] <= s["counts"]["tagged_prior"]
    assert 0 <= s["freeCashFlow"] <= s["counts"]["not_found"]
    assert all(0 <= row[k] <= 1 for row in s["byDigits"] for k in ("found", "wrongCompany", "offByOne"))


def test_the_committed_site_data_carries_the_check():
    """site/data.js is generated locally and committed; fail if it is behind the saved report."""
    import json
    report = build_site.load_xbrl_report()
    if report is None:
        return
    text = open(build_site.OUT_PATH, encoding="utf-8").read()
    data = json.loads(text[text.index("window.SITE_DATA = ") + len("window.SITE_DATA = "):].rstrip().rstrip(";"))
    assert data["xbrl"] == build_site.xbrl_summary(report)
