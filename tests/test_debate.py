import json

import pytest

from debate import check_citations, parse_turn


def reply(**turn):
    return json.dumps(turn)


GOOD = {"argument": "A case.", "claims": [{"claim": "c", "quote": "some words from the filing here"}]}


def test_good_turn_parses():
    assert parse_turn(reply(**GOOD))["argument"] == "A case."


def test_null_quote_is_rejected_so_the_agent_can_retry():
    bad = {"argument": "x", "claims": [{"claim": "c", "quote": None}]}
    with pytest.raises(ValueError, match="quote"):
        parse_turn(reply(**bad))


def test_missing_claims_is_rejected():
    with pytest.raises(ValueError, match="claims"):
        parse_turn(reply(argument="x"))


def test_text_around_the_json_is_ignored():
    assert parse_turn("Here you go:\n" + reply(**GOOD) + "\nHope that helps")["claims"]


def test_check_citations_marks_each_claim():
    turn = {"claims": [{"claim": "c", "quote": "not in the filing at all, nothing alike"}]}
    check_citations(turn, "A short filing about something different entirely.")
    assert turn["claims"][0]["verified"] is False
    assert "score" in turn["claims"][0]


def test_unknown_judge_model_is_refused_before_any_api_call():
    import pytest
    from llm import ask_llm
    with pytest.raises(ValueError, match="No price known"):
        ask_llm("system", [{"role": "user", "content": "hi"}], model="claude-not-a-model")


# ---- the judge's verdict is validated like the debaters' turns -------------

import debate
from debate import format_transcript, parse_verdict


def scores(**over):
    s = {"bull": {"evidence": 7, "logic": 6, "responsiveness": 5},
         "bear": {"evidence": 8, "logic": 7, "responsiveness": 6}}
    s.update(over)
    return s


GOOD_VERDICT = {"scores": scores(), "winner": "bear", "reasoning": "x"}


def test_good_verdict_parses():
    assert parse_verdict(json.dumps(GOOD_VERDICT))["winner"] == "bear"


@pytest.mark.parametrize("bad", [
    {**GOOD_VERDICT, "winner": "Bear"},                    # wrong case would count as not-bear
    {**GOOD_VERDICT, "winner": "draw"},
    {**GOOD_VERDICT, "scores": scores(bull={"evidence": 7, "logic": 6})},                       # missing criterion
    {**GOOD_VERDICT, "scores": scores(bull={"evidence": 7, "logic": 6, "responsiveness": 5, "style": 9})},  # extra key
    {**GOOD_VERDICT, "scores": scores(bear={"evidence": 11, "logic": 7, "responsiveness": 6})},  # out of range
    {**GOOD_VERDICT, "scores": scores(bear={"evidence": "8", "logic": 7, "responsiveness": 6})},  # not a number
    {**GOOD_VERDICT, "scores": scores(bear={"evidence": True, "logic": 7, "responsiveness": 6})},  # bool is not a score
    {"winner": "tie"},                                     # no scores
])
def test_bad_verdicts_are_rejected_so_the_judge_can_retry(bad):
    with pytest.raises(ValueError):
        parse_verdict(json.dumps(bad))


def test_judge_retries_once_when_the_first_verdict_is_unusable(monkeypatch):
    replies = iter([json.dumps({**GOOD_VERDICT, "winner": "Bear"}), json.dumps(GOOD_VERDICT)])
    calls = []
    monkeypatch.setattr(debate, "ask_llm", lambda system, messages, model=None: (calls.append(len(messages)), next(replies))[1])
    rounds = [{"round": 1, "bull": {"argument": "a", "claims": []}, "bear": {"argument": "b", "claims": []}}]
    assert debate.judge(rounds)["winner"] == "bear"
    assert calls == [1, 3]                                 # the retry sees the bad reply and the complaint


def test_judge_gives_up_after_one_retry(monkeypatch):
    monkeypatch.setattr(debate, "ask_llm", lambda *a, **k: json.dumps({**GOOD_VERDICT, "winner": "Bear"}))
    rounds = [{"round": 1, "bull": {"argument": "a", "claims": []}, "bear": {"argument": "b", "claims": []}}]
    with pytest.raises(ValueError, match="winner"):
        debate.judge(rounds)


# ---- the transcript order is what the listing-order experiments vary --------

def test_format_transcript_lists_the_chosen_side_first_in_every_round():
    claim = {"claim": "c", "quote": "q", "verified": True, "score": 100.0}
    rounds = [{"round": r, "bull": {"argument": f"BULL{r}", "claims": [claim]},
               "bear": {"argument": f"BEAR{r}", "claims": [{**claim, "verified": False, "score": 61.0}]}} for r in (1, 2)]
    bull_first = format_transcript(rounds, first="bull")
    bear_first = format_transcript(rounds, first="bear")
    assert bull_first.index("BULL1") < bull_first.index("BEAR1") < bull_first.index("ROUND 2") < bull_first.index("BULL2")
    assert bear_first.index("BEAR1") < bear_first.index("BULL1") < bear_first.index("ROUND 2") < bear_first.index("BEAR2")
    assert "[VERIFIED, match 100.0]" in bull_first and "[NOT VERIFIED, match 61.0]" in bull_first


def test_the_command_line_saves_to_scratch_not_the_committed_debates():
    import inspect
    assert debate.SCRATCH_DIR != debate.DEBATE_DIR
    assert debate.SCRATCH_DIR.startswith(debate.DEBATE_DIR)
    main_block = inspect.getsource(debate).split('if __name__ == "__main__":')[1]
    assert "save_debate(debate, SCRATCH_DIR)" in main_block
