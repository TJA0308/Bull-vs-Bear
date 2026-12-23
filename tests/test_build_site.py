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
    import fetch
    asked = {}
    monkeypatch.setattr(build_site, "get_cik", lambda t: "0000000001")
    monkeypatch.setattr(build_site, "get_10k_by_accession",
                        lambda cik, acc: asked.setdefault("filing", {"accession": acc, "document": "old.htm", "date": "d"}))
    monkeypatch.setattr(build_site, "get_filing_html", lambda t, cik, filing: asked.setdefault("html_for", filing["accession"]))
    build_site.download_saved_filing("ZZZ", "0001-26-000001")
    assert asked["html_for"] == "0001-26-000001"
