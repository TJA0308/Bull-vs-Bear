[Back to the README](../README.md) · [Live site](https://tja0308.github.io/Bull-vs-Bear/)

# Findings: Bull vs. Bear

Sixteen large companies, one 2-round debate per setup, judged repeatedly. Raw data is in `results/` and `debates/`. **Read every percentage below as one draw:** regenerating the same debates moved the bear's share by tens of points (finding 5). Comparisons that judge the *same* debates twice (finding 1) are not affected.

## 1. Which model judges changes who wins

<img src="judge-shift.svg" alt="Same 32 debates judged by Haiku 5.5, gpt-oss-120b and Sonnet 5.5. Bear wins 65, 49 and 29 percent." width="880">

The same 32 saved debates, judged by a second model (Sonnet 5.5). Before running it I fixed the decision rule: a drop of 20 points or more in the bear's share means the judge is the driver, under 10 means it is not. The drop was **35 points**, so the verdict is **judge-driven**.

| | Haiku 5.5 | Sonnet 5.5 |
|---|---|---|
| Bear's share of verdicts | **65%** | **29%** |
| Bull's share of verdicts | 5% | 51% |
| Ties | 30% | 20% |
| Mean margin, bull minus bear (30-point scale) | -1.88 | +0.55 |
| Setup where bull speaks first: bear's share | 71% | 27% |
| Setup where bear speaks first: bear's share | 58% | 31% |

Sonnet scored the bull higher in **28 of 32 debates** and lower in 3. Per criterion, the bear's lead over the bull shrinks or flips:

| Bull minus bear, mean score | Haiku 5.5 | Sonnet 5.5 |
|---|---|---|
| Evidence | -0.32 | -0.03 |
| Logic | -0.57 | +0.16 |
| Responsiveness | -0.98 | +0.43 |

**What this does not say.** Neither judge is "right": there is no ground truth for which side is correct, and Sonnet now leans slightly bull. Both judges are Claude models, so a bias shared by the whole model family is not tested (see the third judge below). Thirty-two debates is a small sample, though a 35-point shift in 28 of 32 is not noise.

**A third judge from another family (Phase E).** The same 32 debates went to `openai/gpt-oss-120b`, an open-weight model served by Groq, under the same rule: shift = Haiku's bear share minus the new judge's.

| | Haiku 5.5 | Sonnet 5.5 | gpt-oss-120b |
|---|---|---|---|
| Bear's share of verdicts | 65% | 29% | **49%** |
| Mean margin, bull minus bear (30-point scale) | -1.88 | +0.55 | -0.73 |
| Shift from Haiku | | +35 points, judge-driven | **+16 points, inconclusive** |

The new judge sits between the two Claude judges: it gives the bear less than Haiku does (kinder to the bull in 22 of 32 debates, harsher in 10) but far more than Sonnet. The spread between the highest and lowest judge is 35 points. So the bear's edge is not specific to Haiku, since a non-Claude judge also leaned bear, but it is not a stable property of the debates either, because the judges disagree by tens of points. The rule's answer is **inconclusive**, and I do not read more into it than that. Caveats fixed in advance: one draw of Claude-written debates, one non-Claude model, and no ground truth. The judge was also picked after two free Gemini models ran out of daily quota on a few debates (those partial numbers are not used); the thresholds never changed. The full story is in the `bias.py` docstring.

## 2. Part of the bear's edge is the debate format

When the bull speaks first, the bear always replies last. The "responsiveness" gap between the sides (bull minus bear, in points) is -1.10 in that setup and -0.85 when the bear speaks first, over 48 judgments each. (An earlier read of the 16 single saved verdicts gave -1.12 against -0.19, which made the drop look larger than it is.) So the format explains only a small part of the edge. The evidence and logic gaps stay about the same either way (about -0.3 and -0.6).

## 3. It is not an artifact of how the transcript was listed

Judging in the order the debate was actually spoken left the bear's edge essentially unchanged (it won 71% and 58% of judgments in the two setups, the bull 6% and 4%).

<details>
<summary><b>Judge bias test: the full table (listing order, Haiku 5.5)</b></summary>

<br>

Each debate was judged 3 times with bull listed first and 3 times with bear listed first (96 judgments per setup), in two setups: bull speaks first (original) or bear speaks first.

| | Bull speaks first | Bear speaks first |
|---|---|---|
| Bull wins | 4% | 8% |
| Tie | 25% | 36% |
| Bear wins | 71% | 55% |
| Bonus for the side listed first (points of 30, 95% range) | +0.2 (-0.2 to +0.6) | +0.4 (-0.2 to +1.0) |
| Judge disagrees with itself, same order | 28% of debates | 19% |
| Majority verdict changes when order is swapped | 31% | 44% |
| Swap-and-average: disagreement afterward | 6% | 19% |

- **No clear effect of listing order on scores.** Both ranges include zero (the interval uses a t critical value, wider than 1.96 with only 16 debates).
- **Order swaps flip verdicts more than rerunning only in the second setup** (44% against a 19% baseline), yet the score bonus stays small.
- **Swap-and-average helped in one setup and not the other** (28% to 6%, then 19% to 19%), so it is not a reliable fix on this much data.
- **A confound in the listing test.** When the judge lists the side that spoke second first, it reads a reply before the argument it answers. That is why finding 3 above reran everything in speaking order.

</details>

## 4. Quote verification works, and the number rule matters

<img src="quote-check.svg" alt="Three quotes: a real one verified, one with a changed number rejected, and a fabricated one not verified" width="880">

- **190 of 192 quotes (99.0%)** were found in the filing. The two misses scored 72 and 82 against a pass mark of 90. Pasting the same 192 quotes against another company's filing never passed (best score 88.3, none verified).
- **The fuzzy score cannot see a changed figure.** Of the 127 quotes that contain a number, 98 could be tested by changing the last digit of the first number (the other 29 start with a number that ends in a comma or period, which the test skips). All 98 still scored 90 or more. So the checker also requires every number in the quote to appear in the part of the filing it matched. That rejects all 98, and none of the 192 real verdicts changed.
- **Limit:** it still accepts a one-word wording change (91% of quotes with a word swapped). A verified quote proves the words are in the filing, not that they support the claim.

## 5. One debate per company is too noisy to pin down the bear's share

A control run (Phase C): the 16 debates were regenerated from identical input and judged the same way. The bear's share of verdicts fell from **71% to 42%**, mostly because bear wins became ties (bull 6% to 0%, tie 23% to 58%). Per-company results did not repeat (AAPL went from 67% to 0%). The average score margin moved far less (-1.96 to -1.40 on a 30-point scale), and the bull won 0 to 10% of judgments in every run, so the *direction* of the bear's edge looks stable while its *size* does not.

This is why the pre-set rule returned "too noisy to read" for the second Phase C question: giving the debaters equal-size chunks of Risk Factors and MD&A produced a 58% bear share, which is inside that noise. Phase B's judge comparison is unaffected, because both judges scored the very same debates.

## 6. With five draws, the bear's edge is real for this judge, and the input is not the cause

Phase D repeated the debates: 5 independent draws of the 16 companies on the full input and 5 on the balanced input, judged by Haiku 5.5. The rule was committed before the run and uses the mean score margin per draw, because that was the steadier measure. It cost $1.53.

| | Full input (5 draws) | Balanced input (5 draws) |
| --- | --- | --- |
| Mean margin, 30-point scale (negative = bear ahead) | **-1.89** | **-1.91** |
| Spread between draws (sd) | 0.32 | 0.39 |
| Bear share per draw | 71, 42, 62, 62, 69% | 58, 73, 56, 54, 62% |

- **The bear's lead is real under this judge:** -1.89 with a 95% interval of ±0.40, entirely below zero, though small: under 2 points out of 30. The bull won 0 to 10% of judgments in every draw.
- **Input balance is not what drives it:** balanced minus full is -0.02 ±0.54, far inside the 1-point size set as mattering. Equal-size chunks of Risk Factors and MD&A did not help the bull.
- **Shares from one draw are good to roughly ±15 points** (the bear share ranged 42% to 73% on near-identical setups), which is why the earlier single-draw percentages carry a caveat.
- **Limits:** this is Haiku judging, bull speaking first. Under Sonnet the original debates came out slightly *bull*-ahead (Phase B), so the bear's edge belongs to this judge, not to the debates alone. The bear-first setup was not repeated.

## 7. A model check of "does the quote support the claim" did not pass its own test

The code checker proves a quote's words are in the filing, not that they back the claim. So I tried a second layer: one Haiku call per claim and quote pair, answering yes, partly or no. Before any model call I fixed a keep-or-drop rule and hand-labelled 40 pairs (30 real, 10 deliberately mismatched). The rule needed 70% exact agreement, 85% agreement on "supported at all", and at most 20% of my "no" pairs let through.

| | Needed | Result |
| --- | --- | --- |
| Exact agreement (yes / partly / no) | 70% | **48%** |
| Agreement on supported at all vs no | 85% | **68%** (always saying "yes" scores 75%) |
| My "no" pairs the model let through | at most 20% | **60%** (6 of 10) |

**Verdict under the pre-set rule: dropped.** It is not on the site. Cost $0.003.

- **Why this number should be read with care:** the model labelled 9 of the 10 hand-built mismatches "no", yet my labels called 6 of those 10 "partly" or "yes" (5 of the 9 the model called "no"), including a free-cash-flow table against a claim about segment EBIT. So either some of my labels are wrong or my labelling was too loose, and 40 pairs is a very small test. The result says the check was not shown to agree with these labels, not that the idea is bad.
- **Not changed after seeing it:** the thresholds and the verdict stay as committed.

## 8. The dollar amounts the analysts wrote mostly exist in the filing, and a match proves more the more digits it shows

The quote checker (finding 4) only covers quotes. The argument and each claim are free text, so a sentence like "Net sales rose to $478.8 billion" had no check at all. Every 10-K is inline XBRL: the numbers in its statements are tagged in the HTML with a concept, period and unit. `xbrl.py` reads those tags from the same cached filing the agents read, and looks up every dollar amount with a scale word ("$12.5 billion", "$300 million") written in the arguments and claims. It also asks whether the filing's own text states that amount. No model is involved and it costs nothing: it runs on the cached filings in about 25 seconds.

**423 dollar amounts in 15 debates** (Alphabet's debate wrote none):

| What the check found | Amounts | Share |
| --- | --- | --- |
| A fact tagged for the fiscal year being debated | 309 | 73% |
| The filing's own text states that amount | 73 | 17% |
| Only an earlier year's tagged fact | 14 | 3% |
| Not found | 27 | 6% |

A match can be luck, so the same check was run on wrong amounts. "Found" here means tagged for the year or stated in the text.

| Digits the amount shows | Amounts | Found | Same amounts, another company's filing | Last digit changed by one |
| --- | --- | --- | --- | --- |
| 1 to 2 (for example "$6.0 billion") | 129 | 97% | 72% | 74% |
| 3 (for example "$85.8 billion") | 168 | 88% | 16% | 27% |
| 4 or more (for example "$478.8 billion") | 126 | 87% | **4%** | **1%** |

<img src="number-check.svg" alt="Share of dollar amounts found in the real filing against another company's filing, by number of digits: 97 against 72 percent for 1 to 2 digits, 88 against 16 for 3 digits, 87 against 4 for 4 or more digits." width="880">

- **Four or more digits is real evidence; one or two digits is almost none.** A wrong company's filing "finds" 72% of the short amounts, so their 97% says nothing. For the long ones a wrong filing finds 4% and a one-digit slip 1%, against 87% for the real amounts.
- **No stale-year number turned up.** Of the 14 that match only an earlier year's fact, 12 come right after words like "from" or "versus" ("fell from $7.61 billion to $5.43 billion"), which is what a comparison should do. The other two are chance hits on unrelated facts (one the model itself marked as its own arithmetic).
- **"Not found" does not mean wrong.** The 27 are 12 distinct amounts. Each was looked up in the filing text by hand (a one-off check, not part of the repo's code): all 12 are there, written as table rows or in sentences with no scale word, such as `Free cash flow $ 38,219 $ 11,194` (Amazon), `Services 93,943` (Apple) and `$21,301` for cash and short-term investments (Costco). 15 of the 27 are free cash flow, a figure each company defines for itself, which is neither tagged nor written as "$X billion", so this check cannot see it. The result is that every checked amount was traced to the filing; it is not that every amount was proved right.
- **This is an audit, not a pre-set test.** Unlike findings 1 to 7 there was no decision rule written first, and the design changed once after the first run: the filing's prose now outranks an earlier-year tag (short amounts kept matching unrelated old facts), and the control above was added to show how much luck is worth. The tests also caught a real bug before the final run: the SEC spells one number format two ways, and only one was handled. The counts above are from the final version.
- **Limits:** only dollar amounts with a scale word are checked. Percentages, growth rates and 14 bare per-share or price amounts are not. A match means a fact with that value exists, not that the analyst used the right one. A sum, or a figure like free cash flow, cannot be confirmed. It covers 15 debates written by one model (Haiku 5.5).

