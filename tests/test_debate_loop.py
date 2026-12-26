"""Offline tests for the debate loop: Agent.speak, run_debate, citation_stats, save_debate.

No test here calls a model. A scripted fake stands in for debate.ask_llm, so the
tests can check exactly what each agent is shown, who speaks in what order, what
a retry sends, and what the finished debate record holds.
"""
import json
from collections import namedtuple
from datetime import datetime

import pytest

import debate
from debate import (JUDGE_SYSTEM, OUTPUT_FORMAT, Agent, check_citations,
                    citation_stats, run_debate, save_debate)

REAL_QUOTE = "supply chain disruptions could adversely affect our results of operations"
INVENTED_QUOTE = "the company will triple its revenue every single quarter forever"
SECTIONS = {
    "filing": "FAKE-FILING-2025",
    "risk_factors": f"Item 1A. We warn that {REAL_QUOTE}. Other risks follow.",
    "mdna": "Item 7. Revenue grew and management discussed the year.",
}
VERDICT = {
    "scores": {"bull": {"evidence": 6, "logic": 6, "responsiveness": 6},
               "bear": {"evidence": 7, "logic": 7, "responsiveness": 7}},
    "winner": "bear",
    "reasoning": "x",
}

Call = namedtuple("Call", "who system messages model")


def good_turn(argument="An argument.", quote=REAL_QUOTE):
    """A reply the debater parser accepts."""
    return json.dumps({"argument": argument, "claims": [{"claim": "a claim", "quote": quote}]})


def turn_json(side, n):
    """The fake's default turn: one quote that is in the filing, one that is not."""
    return json.dumps({
        "argument": f"{side} argument {n}",
        "claims": [{"claim": f"{side} claim {n}a", "quote": REAL_QUOTE},
                   {"claim": f"{side} claim {n}b", "quote": INVENTED_QUOTE}],
    })


class FakeModel:
    """Stands in for ask_llm. Tells the callers apart by their system prompt.

    script["bull"] etc. is a list of replies used first-in-first-out; when it
    runs out the fake falls back to a well-formed default. Every call adds a
    fixed amount to self.totals, which the tests swap in for llm.totals.
    """

    def __init__(self):
        self.calls = []
        self.script = {}
        self.tickers = []
        self.totals = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost": 0.0}

    @staticmethod
    def who(system):
        if system == JUDGE_SYSTEM:
            return "judge"
        return "bull" if "BULL analyst" in system else "bear"

    def __call__(self, system, messages, max_tokens=4000, model=None):
        who = self.who(system)
        # Record a COPY of the list: Agent keeps appending to its own list after
        # the call, and a reference would show the later state, not what was sent.
        self.calls.append(Call(who, system, list(messages), model))
        n = sum(1 for c in self.calls if c.who == who)
        queue = self.script.get(who)
        if queue:
            reply = queue.pop(0)
        elif who == "judge":
            reply = json.dumps(VERDICT)
        else:
            reply = turn_json(who, n)
        self.totals["calls"] += 1
        self.totals["input_tokens"] += 100
        self.totals["output_tokens"] += 50
        self.totals["cost"] += 0.01
        return reply

    def speakers(self):
        return [c.who for c in self.calls]

    def last_message(self, index):
        return self.calls[index].messages[-1]["content"]


@pytest.fixture
def fake(monkeypatch):
    model = FakeModel()
    monkeypatch.setattr(debate, "ask_llm", model)
    monkeypatch.setattr(debate, "totals", model.totals)

    def get_sections(ticker):
        model.tickers.append(ticker)
        return dict(SECTIONS)

    monkeypatch.setattr(debate, "get_sections", get_sections)
    return model


# ---- Agent.speak: what each debater is shown --------------------------------

def test_first_turn_shows_the_filing_then_asks_for_an_opening(fake):
    Agent("bull", "AAPL", "FILING TEXT").speak()
    prompt = fake.calls[0].messages[0]["content"]
    assert prompt.startswith("FILING EXCERPTS:\nFILING TEXT")
    assert prompt.endswith("Give your opening argument.")
    assert "opponent" not in prompt


@pytest.mark.parametrize("side, word", [("bull", "BULL"), ("bear", "BEAR")])
def test_system_prompt_names_the_side_the_ticker_and_the_output_format(fake, side, word):
    Agent(side, "AAPL", "FILING TEXT").speak()
    system = fake.calls[0].system
    assert f"{word} analyst in a debate about AAPL" in system
    assert system.endswith(OUTPUT_FORMAT)


def test_a_first_turn_that_answers_an_opponent_still_shows_the_filing_first(fake):
    Agent("bear", "AAPL", "FILING TEXT").speak("BULL SAYS HI")
    prompt = fake.calls[0].messages[0]["content"]
    assert prompt.index("FILING TEXT") < prompt.index("BULL SAYS HI") < prompt.index("Give your opening argument.")


def test_later_turns_carry_history_and_do_not_resend_the_filing(fake):
    fake.script["bull"] = [good_turn("first"), good_turn("second")]
    agent = Agent("bull", "AAPL", "FILING TEXT")
    agent.speak()
    turn = agent.speak("THE REBUTTAL TARGET")
    assert turn["argument"] == "second"

    sent = fake.calls[1].messages
    assert [m["role"] for m in sent] == ["user", "assistant", "user"]
    assert sent[1]["content"] == good_turn("first")            # it remembers its own reply
    assert "THE REBUTTAL TARGET" in sent[2]["content"] and "Rebut" in sent[2]["content"]
    assert sum("FILING TEXT" in m["content"] for m in sent) == 1   # the filing is shown once, in turn one


# ---- Agent.speak: the one retry ---------------------------------------------

def test_a_badly_shaped_reply_gets_one_retry_that_names_the_problem(fake):
    bad = json.dumps({"argument": "x", "claims": [{"claim": "c", "quote": None}]})
    fake.script["bull"] = [bad, good_turn("fixed")]
    agent = Agent("bull", "AAPL", "FILING TEXT")
    assert agent.speak()["argument"] == "fixed"

    assert len(fake.calls) == 2
    retry = fake.calls[1].messages
    assert [m["role"] for m in retry] == ["user", "assistant", "user"]
    assert retry[1]["content"] == bad                          # the model sees what it got wrong
    assert "not usable" in retry[2]["content"] and "quote" in retry[2]["content"]
    assert len(agent.messages) == 4                            # the retry stays in its history


def test_a_reply_with_no_json_gets_the_same_retry(fake):
    fake.script["bear"] = ["Sorry, I cannot do that.", good_turn("ok")]
    assert Agent("bear", "AAPL", "FILING TEXT").speak()["argument"] == "ok"
    assert len(fake.calls) == 2


def test_two_bad_replies_in_a_row_raise_after_exactly_two_calls(fake):
    fake.script["bull"] = ["nope", "still nope", good_turn("never reached")]
    with pytest.raises(ValueError):
        Agent("bull", "AAPL", "FILING TEXT").speak()
    assert len(fake.calls) == 2


def test_the_complaint_quotes_only_the_start_of_a_long_error(fake):
    fake.script["bull"] = ["x" * 1000, good_turn()]
    Agent("bull", "AAPL", "FILING TEXT").speak()
    complaint = fake.calls[1].messages[-1]["content"]
    assert "x" * 100 in complaint                              # some of the error is passed on
    assert "x" * 200 not in complaint                          # but cut at 200 characters, not the full echo


# ---- run_debate: who speaks, in what order, seeing what ----------------------

def test_two_rounds_go_bull_bear_bull_bear_then_the_judge(fake):
    run_debate("AAPL")
    assert fake.speakers() == ["bull", "bear", "bull", "bear", "judge"]


def test_bear_first_flips_the_order_inside_every_round(fake):
    run_debate("AAPL", bull_first=False)
    assert fake.speakers() == ["bear", "bull", "bear", "bull", "judge"]


@pytest.mark.parametrize("n", [1, 2, 3])
def test_the_number_of_rounds_sets_the_number_of_calls(fake, n):
    result = run_debate("AAPL", num_rounds=n)
    assert len(fake.calls) == 2 * n + 1 and fake.speakers()[-1] == "judge"
    assert [r["round"] for r in result["rounds"]] == list(range(1, n + 1))


def test_each_side_answers_the_opponents_latest_argument(fake):
    run_debate("AAPL")                                         # calls: bull1, bear1, bull2, bear2, judge
    assert "Your opponent argued" not in fake.calls[0].messages[0]["content"]   # nobody to answer yet
    assert "bull argument 1" in fake.last_message(1)           # bear answers bull's opening
    assert "bear argument 1" in fake.last_message(2)           # bull answers bear, not itself
    assert "bull argument" not in fake.last_message(2)
    assert "bull argument 2" in fake.last_message(3)           # bear answers the argument bull just made
    assert "bull argument 1" not in fake.last_message(3)


def test_when_bear_opens_the_first_bull_turn_still_gets_the_filing_and_the_opening(fake):
    run_debate("AAPL", bull_first=False)
    assert "Your opponent argued" not in fake.calls[0].messages[0]["content"]
    first_bull_prompt = fake.calls[1].messages[0]["content"]
    assert "FILING EXCERPTS" in first_bull_prompt and "bear argument 1" in first_bull_prompt


def test_both_debaters_see_the_same_filing_text_and_keep_separate_histories(fake):
    run_debate("AAPL")
    expected = debate.build_filing_text(SECTIONS)
    assert fake.calls[0].messages[0]["content"].startswith(f"FILING EXCERPTS:\n{expected}")
    assert fake.calls[1].messages[0]["content"].startswith(f"FILING EXCERPTS:\n{expected}")
    bull_round_two = fake.calls[2].messages
    assert [m["role"] for m in bull_round_two] == ["user", "assistant", "user"]
    assert "bear" not in bull_round_two[1]["content"]          # bull's history holds only bull's own reply


def test_the_ticker_is_upper_cased_before_the_filing_is_fetched(fake):
    result = run_debate("aapl")
    assert fake.tickers == ["AAPL"] and result["ticker"] == "AAPL"
    assert "debate about AAPL" in fake.calls[0].system


def test_an_unknown_input_mode_fails_before_any_model_call(fake):
    with pytest.raises(ValueError, match="input_mode"):
        run_debate("AAPL", input_mode="nope")
    assert fake.calls == []


def test_a_debater_that_fails_twice_stops_the_debate_before_the_judge(fake):
    fake.script["bull"] = ["bad", "bad"]
    with pytest.raises(ValueError):
        run_debate("AAPL")
    assert fake.speakers() == ["bull", "bull"]


def test_a_retry_inside_the_loop_does_not_disturb_the_rounds(fake):
    fake.script["bull"] = ["oops", good_turn("BULL R1"), good_turn("BULL R2")]
    result = run_debate("AAPL")
    assert fake.speakers() == ["bull", "bull", "bear", "bull", "bear", "judge"]
    assert result["rounds"][0]["bull"]["argument"] == "BULL R1"      # the usable turn, not the bad one
    assert "BULL R1" in fake.last_message(2)                         # bear answers the usable turn
    assert result["usage"]["calls"] == 6                             # and the retry is counted


def test_the_judge_inside_run_debate_lists_bull_first_even_when_bear_spoke_first(fake):
    """Pins current behaviour: run_debate calls judge(rounds) with the default listing order.

    The experiments do not use this stored verdict for bear-first debates; they
    re-judge in speaking order (bias.judge_in_speaking_order). So this is a fact
    about the saved `judge` field, not a bug in the results.
    """
    run_debate("AAPL", bull_first=False)
    transcript = fake.last_message(4)
    assert transcript.index("BULL:") < transcript.index("BEAR:")


# ---- run_debate: the record it returns --------------------------------------

def test_the_record_has_the_fields_the_site_and_experiments_read(fake):
    result = run_debate("AAPL", num_rounds=2, bull_first=False, input_mode="full")
    assert set(result) == {"ticker", "filing", "model", "created", "bull_first", "input_mode",
                           "rounds", "citations", "judge", "usage"}
    assert result["filing"] == "FAKE-FILING-2025"
    assert result["model"] == debate.MODEL
    assert result["bull_first"] is False and result["input_mode"] == "full"
    assert datetime.fromisoformat(result["created"]).tzinfo is not None     # timezone-aware
    assert result["judge"]["winner"] == "bear"
    for r in result["rounds"]:
        for side in ("bull", "bear"):
            assert all({"verified", "score"} <= set(c) for c in r[side]["claims"])


def test_quotes_are_checked_by_code_against_the_text_the_debaters_saw(fake):
    result = run_debate("AAPL")
    real, invented = result["rounds"][0]["bull"]["claims"]
    assert real["verified"] is True and real["score"] == 100.0
    assert invented["verified"] is False and invented["score"] < 90


def test_a_model_cannot_vouch_for_its_own_quote(fake):
    liar = json.dumps({"argument": "a", "claims": [
        {"claim": "c", "quote": INVENTED_QUOTE, "verified": True, "score": 100.0}]})
    fake.script["bull"] = [liar, good_turn("b2")]
    claim = run_debate("AAPL")["rounds"][0]["bull"]["claims"][0]
    assert claim["verified"] is False and claim["score"] < 90


def test_balanced_mode_checks_quotes_against_the_shorter_text_the_debaters_saw(fake, monkeypatch):
    filler = " ".join(f"word{i}" for i in range(debate.BALANCED_WORDS + 100))
    long_sections = {**SECTIONS, "risk_factors": f"{filler} {REAL_QUOTE}."}
    monkeypatch.setattr(debate, "get_sections", lambda ticker: dict(long_sections))
    full = run_debate("AAPL", input_mode="full")["rounds"][0]["bull"]["claims"][0]
    balanced = run_debate("AAPL", input_mode="balanced")["rounds"][0]["bull"]["claims"][0]
    assert full["verified"] is True            # the quote is in the full text
    assert balanced["verified"] is False       # it was cut off, so it cannot be verified


def test_citation_summary_matches_the_rounds(fake):
    result = run_debate("AAPL")
    assert result["citations"] == citation_stats(result["rounds"])
    assert result["citations"]["bull"] == {"verified": 2, "total": 4}
    assert result["citations"]["overall"] == {"verified": 4, "total": 8, "accuracy": 0.5}


def test_usage_is_this_debates_own_cost_not_the_running_total(fake):
    fake.totals.update(calls=7, input_tokens=1000, output_tokens=500, cost=1.23)   # earlier work in the process
    result = run_debate("AAPL")
    assert result["usage"] == {"calls": 5, "input_tokens": 500, "output_tokens": 250, "cost_usd": 0.05}
    assert fake.totals["calls"] == 12                                      # the running total keeps growing


# ---- citation_stats and check_citations -------------------------------------

def rounds_with(bull, bear):
    """Rounds holding only the field citation_stats reads. Each list is one round's verified flags."""
    return [{"round": i + 1,
             "bull": {"claims": [{"verified": v} for v in b]},
             "bear": {"claims": [{"verified": v} for v in r]}}
            for i, (b, r) in enumerate(zip(bull, bear))]


def test_citation_stats_counts_each_side_and_the_overall_accuracy():
    stats = citation_stats(rounds_with([[True, True], [False]], [[True], [False, False]]))
    assert stats["bull"] == {"verified": 2, "total": 3}
    assert stats["bear"] == {"verified": 1, "total": 3}
    assert stats["overall"] == {"verified": 3, "total": 6, "accuracy": 0.5}


def test_citation_stats_rounds_accuracy_to_three_places():
    assert citation_stats(rounds_with([[True, True, False]], [[]]))["overall"]["accuracy"] == 0.667


def test_citation_stats_with_no_claims_gives_zero_not_a_division_error():
    stats = citation_stats(rounds_with([[]], [[]]))
    assert stats["overall"] == {"verified": 0, "total": 0, "accuracy": 0.0}


def test_check_citations_verifies_an_exact_quote_in_place():
    turn = {"claims": [{"claim": "c", "quote": REAL_QUOTE}]}
    check_citations(turn, f"Some text. {REAL_QUOTE}. More text.")
    assert turn["claims"][0]["verified"] is True and turn["claims"][0]["score"] == 100.0


def test_check_citations_overwrites_a_verified_flag_the_model_supplied():
    turn = {"claims": [{"claim": "c", "quote": INVENTED_QUOTE, "verified": True, "score": 100.0}]}
    check_citations(turn, "A filing that says something else entirely about weather and tides.")
    assert turn["claims"][0]["verified"] is False


# ---- save_debate ------------------------------------------------------------

def test_save_debate_writes_ticker_json_and_creates_missing_folders(tmp_path):
    record = {"ticker": "AAPL", "rounds": []}
    path = save_debate(record, str(tmp_path / "a" / "b"))
    assert path == str(tmp_path / "a" / "b" / "AAPL.json")
    assert json.loads((tmp_path / "a" / "b" / "AAPL.json").read_text(encoding="utf-8")) == record


def test_save_debate_keeps_non_ascii_text_readable(tmp_path):
    save_debate({"ticker": "AAPL", "note": "revenue \u2014 up 5% for caf\u00e9"}, str(tmp_path))
    text = (tmp_path / "AAPL.json").read_text(encoding="utf-8")
    assert "revenue \u2014 up" in text and "\\u2014" not in text


def test_save_debate_overwrites_the_same_ticker(tmp_path):
    """Why the command line saves to a scratch folder: a second save replaces the first."""
    save_debate({"ticker": "AAPL", "v": 1}, str(tmp_path))
    save_debate({"ticker": "AAPL", "v": 2}, str(tmp_path))
    assert json.loads((tmp_path / "AAPL.json").read_text(encoding="utf-8"))["v"] == 2
