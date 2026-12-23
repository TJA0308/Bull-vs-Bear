from bias import analyze, majority, pair_verdict


def run(winner, margin=0):
    return {"winner": winner, "margin": margin, "scores": {}}


def debate(bull_first, bear_first):
    """Build one debate's results from two lists of (winner, margin)."""
    return {"bull_first": [run(*x) for x in bull_first],
            "bear_first": [run(*x) for x in bear_first]}


def test_majority_needs_more_than_half():
    assert majority(["bear", "bear", "bull"]) == "bear"
    assert majority(["tie", "tie", "tie"]) == "tie"


def test_three_way_disagreement_is_a_split_not_a_tie():
    assert majority(["bull", "bear", "tie"]) == "split"


def test_pair_verdict_adds_margins():
    assert pair_verdict(run("bull", 5), run("bear", -2)) == "bull"
    assert pair_verdict(run("bull", 3), run("bear", -3)) == "tie"


def test_all_ties_does_not_crash():
    ties = [("tie", 0)] * 3
    summary = analyze({"AAPL": debate(ties, ties)})
    assert summary["bull_wins"] is None
    assert summary["first_listed_wins"] is None
    assert summary["ties"] == 6


def test_a_real_order_flip_is_counted():
    d = debate([("bear", -4)] * 3, [("bull", 4)] * 3)
    assert analyze({"AAPL": d})["order_flip_rate"] == 1.0


def test_split_majority_is_not_counted_as_a_flip():
    d = debate([("bear", -4)] * 3, [("bull", 4), ("bear", -4), ("tie", 0)])
    s = analyze({"AAPL": d})
    assert s["order_flip_rate"] == 0.0
    assert s["unclear_majority_debates"] == 1


def test_position_bonus_is_half_the_margin_gap():
    # Bull is ahead by 6 when listed first and behind by 2 when listed second.
    d = debate([("bull", 6)] * 3, [("bear", -2)] * 3)
    assert analyze({"AAPL": d})["first_position_bonus_points"] == 4.0


def test_chronological_summary_counts_and_instability():
    from bias import analyze_chronological
    runs = {
        "AAPL": [run("bear", -3), run("bear", -5), run("bear", -1)],
        "MSFT": [run("bull", 2), run("tie", 0), run("bear", -2)],
    }
    s = analyze_chronological(runs)
    assert s["counts"] == {"bull": 1, "tie": 1, "bear": 4}
    assert s["same_order_instability"] == 0.5
    assert s["mean_margin"] == -1.5


def test_chronological_summary_of_nothing_is_none():
    from bias import analyze_chronological
    assert analyze_chronological({}) is None


# --- Phase B: does a different judge change the bear's share? ---

def scored(winner, margin, bull=(7, 7, 7), bear=(7, 7, 7)):
    keys = ("evidence", "logic", "responsiveness")
    return {"winner": winner, "margin": margin,
            "scores": {"bull": dict(zip(keys, bull)), "bear": dict(zip(keys, bear))}}


def test_bear_share_counts_judgments():
    from bias import bear_share
    runs = {"AAPL": [run("bear"), run("bear"), run("bull")], "MSFT": [run("tie")] * 3}
    assert bear_share(runs) == 100 * 2 / 6
    assert bear_share({}) is None


def test_judge_verdict_follows_the_preset_rule():
    from bias import judge_verdict
    assert judge_verdict(20) == "judge-driven"
    assert judge_verdict(35) == "judge-driven"
    assert judge_verdict(9.9) == "not judge-driven"
    assert judge_verdict(-9.9) == "not judge-driven"   # moving the other way is also "no drop"
    assert judge_verdict(15) == "inconclusive"
    assert judge_verdict(-15) == "inconclusive"


def test_three_way_uses_common_debates_and_the_preset_rule():
    from bias import three_way
    a = {"base": {"AAPL": [scored("bear", -3)] * 3, "MSFT": [scored("bear", -2)] * 3, "KO": [scored("bear", -1)] * 3}}
    b = {"base": {"AAPL": [scored("bull", 2)] * 3, "MSFT": [scored("bear", -1)] * 3}}          # no KO: dropped
    c = {"base": {"AAPL": [scored("bear", -2)] * 3, "MSFT": [scored("bear", -2)] * 3, "KO": [scored("bear", -1)] * 3}}
    t = three_way([("first", a), ("second", b), ("third", c)])
    assert t["debates"] == 2
    rows = {r["name"]: r for r in t["rows"]}
    assert rows["first"]["bear_share"] == 100.0 and "shift_from_first" not in rows["first"]
    assert rows["second"]["bear_share"] == 50.0
    assert rows["second"]["shift_from_first"] == 50.0 and rows["second"]["verdict_vs_first"] == "judge-driven"
    assert rows["third"]["verdict_vs_first"] == "not judge-driven"
    assert t["spread"] == 50.0
    assert three_way([("first", a), ("empty", {})]) is None


def test_compare_judges_reports_shift_and_paired_directions():
    from bias import compare_judges
    base = {"base": {"AAPL": [scored("bear", -3)] * 3, "MSFT": [scored("bear", -2)] * 3}}
    other = {"base": {"AAPL": [scored("bull", 2)] * 3, "MSFT": [scored("bear", -2)] * 3}}
    c = compare_judges(base, other)
    assert c["debates"] == 2
    assert c["bear_share_base"] == 100.0
    assert c["bear_share_other"] == 50.0
    assert c["shift_points"] == 50.0
    assert c["verdict"] == "judge-driven"
    assert c["debates_other_kinder_to_bull"] == 1   # AAPL moved from -3 to +2
    assert c["debates_other_harsher_on_bull"] == 0  # MSFT unchanged


def test_compare_judges_only_uses_debates_both_judged():
    from bias import compare_judges
    base = {"base": {"AAPL": [scored("bear", -3)] * 3, "MSFT": [scored("bear", -2)] * 3}}
    other = {"base": {"AAPL": [scored("bear", -3)] * 3}}
    assert compare_judges(base, other)["debates"] == 1
    assert compare_judges(base, {}) is None


def test_criterion_gaps_show_which_category_moves():
    from bias import criterion_gaps
    runs = {"AAPL": [scored("bear", -1, bull=(7, 7, 6), bear=(7, 7, 8))]}
    assert criterion_gaps(runs) == {"evidence": 0.0, "logic": 0.0, "responsiveness": -2.0}


def test_default_judge_keeps_the_original_results_file():
    from bias import chrono_path, CHRONO_PATH
    from llm import MODEL
    assert chrono_path() == CHRONO_PATH
    assert chrono_path(MODEL) == CHRONO_PATH
    assert chrono_path("claude-sonnet-5-5") != CHRONO_PATH


def test_slash_in_a_model_id_does_not_make_a_folder():
    from bias import chrono_path
    p = chrono_path("openai/gpt-oss-120b")
    assert p.replace("\\", "/") == "results/chronological_openai_gpt-oss-120b.json"


def test_chronological_run_saves_results_and_never_touches_debate_files(tmp_path, monkeypatch):
    """Regression: a loop variable once shadowed the results path, so the run
    overwrote every saved debate file with the results."""
    import json
    import bias

    debate = {"ticker": "AAPL", "bull_first": True, "rounds": []}
    folder = tmp_path / "debates"
    folder.mkdir()
    debate_file = folder / "AAPL.json"
    debate_file.write_text(json.dumps(debate), encoding="utf-8")
    original = debate_file.read_text(encoding="utf-8")

    results_file = tmp_path / "results.json"
    monkeypatch.setattr(bias, "VARIANTS", {"base": {"bull_first": True}})
    monkeypatch.setattr(bias, "debate_dir", lambda variant: str(folder))
    monkeypatch.setattr(bias, "chrono_path", lambda model=None: str(results_file))
    monkeypatch.setattr(bias, "save_results",
                        lambda results, path: results_file.write_text(json.dumps(results), encoding="utf-8")
                        if path == str(results_file) else (_ for _ in ()).throw(AssertionError(f"wrote to {path}")))
    monkeypatch.setattr(bias, "judge",
                        lambda rounds, first="bull", model=None: {
                            "winner": "bear",
                            "scores": {"bull": {"evidence": 6}, "bear": {"evidence": 7}}})

    bias.run_chronological("some-model")

    assert debate_file.read_text(encoding="utf-8") == original
    saved = json.loads(results_file.read_text(encoding="utf-8"))
    assert len(saved["base"]["AAPL"]) == bias.JUDGE_RUNS


def test_unknown_flags_are_refused_instead_of_being_run_as_tickers(monkeypatch, tmp_path):
    """`--help` used to be read as a ticker, fail, and write an error into the committed results."""
    import pytest
    import bias
    monkeypatch.chdir(tmp_path)
    for flag in ("--help", "-h", "--tickers", "--chrno"):
        with pytest.raises(SystemExit) as e:
            bias.main([flag])
        assert "usage" in str(e.value.code)
    assert not (tmp_path / "results").exists()      # nothing was written
