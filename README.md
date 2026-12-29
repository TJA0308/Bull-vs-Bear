<div align="center">

# Bull vs. Bear

**Two AI agents argue a stock using its real SEC 10-K. Plain code checks every quote. Then the judge gets tested for bias.**

[![Tests](https://github.com/TJA0308/Bull-vs-Bear/actions/workflows/tests.yml/badge.svg)](https://github.com/TJA0308/Bull-vs-Bear/actions/workflows/tests.yml)
[![Deploy site](https://github.com/TJA0308/Bull-vs-Bear/actions/workflows/pages.yml/badge.svg)](https://github.com/TJA0308/Bull-vs-Bear/actions/workflows/pages.yml)
[![Last commit](https://img.shields.io/github/last-commit/TJA0308/Bull-vs-Bear)](https://github.com/TJA0308/Bull-vs-Bear/commits/main)
[![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.13-3776ab?logo=python&logoColor=white)](requirements.txt)
[![Claude](https://img.shields.io/badge/Claude-Haiku%205.5%20%C2%B7%20Sonnet%205.5-d97757?logo=anthropic&logoColor=white)](llm.py)
[![SEC EDGAR](https://img.shields.io/badge/data-SEC%20EDGAR%20%2B%20XBRL-1f3a5f)](fetch.py)
![Cost](https://img.shields.io/badge/cost-about%202%20cents%20per%20debate-1a7f37)

[![Live demo](https://img.shields.io/badge/LIVE%20DEMO-open%20the%20site-2b6cd4?style=for-the-badge)](https://tja0308.github.io/Bull-vs-Bear/)
[![Findings](https://img.shields.io/badge/FINDINGS-read%20the%20details-24292f?style=for-the-badge)](docs/FINDINGS.md)
[![Quick start](https://img.shields.io/badge/QUICK%20START-run%20it-1a7f37?style=for-the-badge)](#quick-start)

[Results](#results) · [Tour](#tour-of-the-site) · [How it works](#how-it-works) · [Quick start](#quick-start) · [Layout](#project-layout) · [Development](#development) · [Limitations](#known-limitations) · [Roadmap](#roadmap)

<img src="docs/demo.gif" alt="Captioned walkthrough of the NVIDIA debate replay on the live site: the bull argues, each quote is looked up in the filing and highlighted as Verified, the bear answers, and the judge's verdict appears." width="800">

<sub>The site's Replay for NVIDIA at normal speed (1x), under 40 seconds, with captions. Each quote is looked up in the 10-K and highlighted where it is found. The last frame shows the judge's verdict. Nothing is called live. <a href="#tour-of-the-site">More screenshots below.</a></sub>

<img src="docs/at-a-glance.svg" alt="Results at a glance: 190 of 192 quotes verified by code, 98 of 98 altered quotes rejected, 90 percent of 423 dollar amounts found in the filing, and the bear's share of wins falling from 65 to 29 percent when the judge model changes." width="860">

</div>

> **Not investment advice.** This is a research and argument tool built for learning.

## TL;DR

- **What:** a bull agent and a bear agent debate one of 16 large companies using only its 10-K (Risk Factors and MD&A). A judge scores the debate.
- **Grounded:** code, not a model, checks every quote. 190 of 192 were real, and altered numbers are rejected. 90% of the 423 dollar amounts match the filing's XBRL data or text.
- **Tested:** the judge is the thing under test. Swapping the judge model moved the bear's share of wins from 65% to 29% on the same debates.
- **Honest:** each decision rule was committed before its run, and a test that failed its own rule was dropped, not rescued. Phase E's judge model changed twice after partial results; that is disclosed.

**Built with:** Python 3.11+ · Anthropic API (Claude Haiku 5.5, Sonnet 5.5) · Groq API (gpt-oss-120b) · SEC EDGAR + XBRL · RapidFuzz · BeautifulSoup · pytest · GitHub Actions + Pages · plain HTML/CSS/JS site, no framework

## Results

| Question | Answer | Details |
|---|---|---|
| Are the quotes real? | **Yes.** 190 of 192 verified, and all 98 altered-number quotes were rejected. | [Finding 4](docs/FINDINGS.md#4-quote-verification-works-and-the-number-rule-matters) |
| Are the dollar figures real? | **Yes, as far as checked.** Of 423 amounts, 90% match a tagged XBRL number or the filing's text, and none was found to be stale or made up. For amounts with four or more digits it is 87% found against 4% for a wrong company's filing. | [Finding 8](docs/FINDINGS.md#8-the-dollar-amounts-the-analysts-wrote-mostly-exist-in-the-filing-and-a-match-proves-more-the-more-digits-it-shows) |
| Does the judge matter? | **A lot.** Same 32 debates: bear wins 65% (Haiku 5.5) vs 29% (Sonnet 5.5), a 35-point shift. | [Finding 1](docs/FINDINGS.md#1-which-model-judges-changes-who-wins) |
| Is it a Claude-only quirk? | **Inconclusive.** A non-Claude judge (gpt-oss-120b) gave the bear 49%, a 16-point shift under the pre-set rule. | [Finding 1, Phase E](docs/FINDINGS.md#1-which-model-judges-changes-who-wins) |
| Does listing order matter? | **No clear effect** on scores. | [Finding 3](docs/FINDINGS.md#3-it-is-not-an-artifact-of-how-the-transcript-was-listed) |
| Is the bear's edge real? | **Small, and only under Haiku:** -1.89 of 30 points (±0.40) over five repeats. Balancing the input did not change it. | [Finding 6](docs/FINDINGS.md#6-with-five-draws-the-bears-edge-is-real-for-this-judge-and-the-input-is-not-the-cause) |
| Does a quote support its claim? | **Not shown.** A model check failed its own pre-set test against hand labels, so it is not used. | [Finding 7](docs/FINDINGS.md#7-a-model-check-of-does-the-quote-support-the-claim-did-not-pass-its-own-test) |

**Read every percentage as one draw.** Regenerating the same debates moved the bear's share by tens of points ([finding 5](docs/FINDINGS.md#5-one-debate-per-company-is-too-noisy-to-pin-down-the-bears-share)). Comparisons that judge the same saved debates twice are not affected.

<div align="center">
<img src="docs/judge-shift.svg" alt="Same 32 debates judged by Haiku 5.5, gpt-oss-120b and Sonnet 5.5. Bear wins 65 percent with Haiku, 49 with gpt-oss and 29 with Sonnet." width="760">
<br><br>
<img src="docs/number-check.svg" alt="Share of dollar amounts found in the real filing against another company's filing, by number of digits: 97 against 72 percent for 1 to 2 digits, 88 against 16 for 3 digits, 87 against 4 for 4 or more digits." width="760">
</div>

## Tour of the site

Screenshots of the [live site](https://tja0308.github.io/Bull-vs-Bear/), taken by [`scripts/record_walkthrough.py`](scripts/record_walkthrough.py) from the real page, so they match what you will see. Click one to open that section.

<div align="center">
<a href="https://tja0308.github.io/Bull-vs-Bear/"><img src="docs/tour/1-landing.png" alt="The landing page: the headline, two verified quotes from the Apple debate, and four key numbers: 16 companies, 99 percent of 192 quotes found in the filing, 192 judgments and 2 cents per debate." width="900"></a>
<br>
<b>1. Landing.</b> <sub>The claim in one line, two verified quotes from the Apple debate, and the numbers behind it.</sub>
<br><br>
<table>
<tr>
<td width="50%" valign="top">
<a href="https://tja0308.github.io/Bull-vs-Bear/#debates"><img src="docs/tour/2-debate.png" alt="A debate page for NVIDIA: the bull's argument with dollar amounts underlined by how well they match the filing, a Verified 100 badge on a claim with its quote and source opened, and the judge's verdict beside it." width="440"></a><br>
<b>2. Read a debate</b><br>
<sub>Pick one of 16 companies. Every claim has a badge, dollar amounts are underlined by whether the filing's numbers contain them, and Source opens the passage a quote came from.</sub>
</td>
<td width="50%" valign="top">
<a href="https://tja0308.github.io/Bull-vs-Bear/#debates"><img src="docs/tour/3-replay.png" alt="The Replay mid-debate: speed buttons 1x, 2x and 4x, a status line reading Round 1 of 2 with 2 of 12 quotes checked and found, and the matched passage in the filing highlighted in yellow." width="440"></a><br>
<b>3. Watch the Replay</b><br>
<sub>Plays a saved debate back at 1x, 2x or 4x and looks each quote up as it appears. The matched passage is highlighted. Nothing is called live.</sub>
</td>
</tr>
<tr>
<td width="50%" valign="top">
<a href="https://tja0308.github.io/Bull-vs-Bear/#debates"><img src="docs/tour/4-verdict.png" alt="The judge's verdict panel for NVIDIA reading Bear wins, with its reasoning and a chart of scores out of 10 for evidence, logic and responsiveness." width="440"></a><br>
<b>4. The verdict</b><br>
<sub>The winner, the judge's reasoning and its scores out of 10 for evidence, logic and responsiveness.</sub>
</td>
<td width="50%" valign="top">
<a href="https://tja0308.github.io/Bull-vs-Bear/#bias"><img src="docs/tour/5-bias.png" alt="The bias test section titled Is the judge fair, with stacked bars of bull, tie and bear wins for four debate setups." width="440"></a><br>
<b>5. Is the judge fair?</b><br>
<sub>The same debates judged under different setups: listing order, who speaks first, then a different judge model, then rerun debates.</sub>
</td>
</tr>
<tr>
<td width="50%" valign="top">
<a href="https://tja0308.github.io/Bull-vs-Bear/#checker"><img src="docs/tour/6-checker.png" alt="The quote checker section titled Can the quote checker be fooled, with a dot plot of match scores for real quotes and four kinds of altered quote against a pass mark of 90." width="440"></a><br>
<b>6. Can the quote checker be fooled?</b><br>
<sub>Real quotes pass 99%. A quote with a changed number passes 0%, and so does a real quote checked against another company's filing.</sub>
</td>
<td width="50%" valign="top">
<a href="https://tja0308.github.io/Bull-vs-Bear/#how"><img src="docs/tour/7-how.png" alt="The How it works section: five stages named Fetch, Extract, Debate, Verify and Judge, each with a short description." width="440"></a><br>
<b>7. How it works</b><br>
<sub>The five stages, with the exact instructions given to the agents and the checker's code one click away.</sub>
</td>
</tr>
</table>
</div>

<div align="right"><sub><a href="#bull-vs-bear">↑ Back to top</a></sub></div>

## Quick start

Browsing the results needs no API key. The debates and results are committed.

```bash
git clone https://github.com/TJA0308/Bull-vs-Bear.git
cd Bull-vs-Bear
python -m http.server 8123 --directory site     # then open http://localhost:8123
```

To run your own debates (Python 3.11+; CI runs 3.11 and 3.13):

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env               # then fill in your keys (the file is git-ignored)
python -m pytest                   # 220 tests, none call an API

python fetch.py NVDA               # download the 10-K, extract Items 1A and 7
python debate.py NVDA              # run one debate (about 2 cents)
```

`.env` needs `ANTHROPIC_API_KEY` and `SEC_USER_AGENT` (your name and email: the SEC requires the `User-Agent` to identify you and asks for no more than about 10 requests per second). `GROQ_API_KEY` is only for the non-Claude judge. Windows PowerShell: `Copy-Item .env.example .env`.

`python debate.py` saves to `debates/scratch/` (git-ignored), so trying it never overwrites the committed debates that the experiments and the site read.

<details>
<summary><b>All commands</b></summary>

<br>

| Goal | Command | Cost |
|---|---|---|
| Download a 10-K and extract the two sections | `python fetch.py NVDA` | free |
| Run one debate and save it to `debates/scratch/` | `python debate.py AAPL` | about 2 cents (5 calls) |
| Run the tests | `python -m pytest` | free |
| Re-print the listing-order bias report | `python bias.py --report` | free |
| Judge saved debates in speaking order (Haiku) | `python bias.py --chrono` | about 4 cents (96 calls) |
| Judge them with another model | `python bias.py --chrono --judge-model claude-sonnet-5-5` | about 80 cents |
| Judge them with a non-Claude model | `python bias.py --chrono --judge-model openai/gpt-oss-120b` | free tier, about 8 cents at paid rates |
| Compare two judges' saved results | `python bias.py --compare claude-sonnet-5-5` | free |
| Compare all three judges | `python bias.py --three-way openai/gpt-oss-120b` | free |
| Re-print the Phase D repeat-draw results | `python phase_d.py --report` | free |
| Re-score the claim-support check | `python claim_support.py --report` | free |
| Check the dollar amounts in the saved debates against the filings' XBRL data | `python xbrl.py` | free, about 25 seconds |
| Rebuild the site data | `python build_site.py` | free |

`build_site.py` reads the cached filings in `data/raw/`, so run `python fetch.py TICKER` first for any company that is not cached. `.github/workflows/pages.yml` publishes `site/` to GitHub Pages on every push to `main` that touches `site/`; it needs no secrets.

</details>

<details>
<summary><b>Sample output of <code>python debate.py AAPL</code></b></summary>

```text
AAPL: filing text is 15,071 words
round 1: bull speaks
round 1: bear speaks
round 2: bull speaks
round 2: bear speaks
judge deliberates

saved debates\scratch\AAPL.json
winner: tie  scores: {'bull': {'evidence': 8, 'logic': 7, 'responsiveness': 7}, 'bear': {'evidence': 7, 'logic': 7, 'responsiveness': 8}}
citations verified: 12/12 (bull 6/6, bear 6/6)
cost: $0.0154 over 5 calls
```

</details>

<div align="right"><sub><a href="#bull-vs-bear">↑ Back to top</a></sub></div>

## How it works

<div align="center">
<img src="docs/pipeline.svg" alt="Pipeline: SEC 10-K to bull and bear agents, to a code-based quote checker, to a judge, to a static site" width="900">
</div>

```mermaid
sequenceDiagram
    autonumber
    participant F as 10-K (Items 1A + 7)
    participant U as Bull agent
    participant E as Bear agent
    participant C as Quote checker (code)
    participant J as Judge
    F->>U: filing excerpts
    F->>E: filing excerpts
    loop 2 rounds
        U->>C: argument + verbatim quotes
        C-->>U: each quote VERIFIED or NOT
        U->>E: argument
        E->>C: rebuttal + verbatim quotes
        C-->>E: each quote VERIFIED or NOT
        E->>U: rebuttal
    end
    C->>J: transcript with verification tags
    J-->>J: score evidence, logic, responsiveness
    J->>J: winner or tie
```

**What the checker does to a quote**

<div align="center">
<img src="docs/quote-check.svg" alt="Three quotes checked against the filing: a real quote is verified, one with a changed number is rejected by the number rule, and a made-up quote is rejected for a low match." width="760">
</div>

**Design choices**

| Choice | Why |
|---|---|
| Code verifies quotes, the LLM never does | A judge that "checks" a quote can hallucinate the check. Python cannot. |
| Dollar amounts are checked against the XBRL tags in the same cached filing | No second source that could disagree, no network call, and it is the exact document the agents read. |
| Quotes need an exact, fuzzy **and number** match | A fuzzy score alone cannot see a changed figure: all 98 quotes with a digit altered still scored 90+. |
| Debates are saved as JSON | The site reads files, so visitors never spend API credits and the demo cannot be run up. |
| One retry on bad model output, then fail loudly | The error is fed back once. Every claim is validated *before* the citation checker runs. |
| Pre-registered thresholds | The judge-comparison rule (20 points big, 10 small) lives in `bias.py` as constants, written before the paid run. |
| Unknown models are refused before any API call | A typo cannot spend money. |
| Every provider goes through `llm.py` | Cost tracking, retries and per-provider limits live in one file. |

<div align="right"><sub><a href="#bull-vs-bear">↑ Back to top</a></sub></div>

## Project layout

New here? Read in this order: [`citations.py`](citations.py) (the quote checker, small and the core idea), [`fetch.py`](fetch.py), [`debate.py`](debate.py), [`bias.py`](bias.py), then [`tests/`](tests).

```text
.
├── fetch.py            EDGAR lookup, download, cache, extract Item 1A and Item 7
├── llm.py              the one place that calls a model: Claude, Gemini, Groq; cost tracking
├── debate.py           bull and bear agents, judge, debate JSON
├── citations.py        does this quote really appear in the filing?
├── xbrl.py             do the dollar amounts in a debate exist in the filing's XBRL data?
├── bias.py             order-swap, speaking-order and judge-model experiments
├── phase_c.py          rerun noise control and balanced-input experiment
├── phase_d.py          five repeat draws per setup
├── claim_support.py    model check "does the quote back the claim" vs hand labels
├── build_site.py       saved debates + results  ->  site/data.js
├── site/               static page: debate replay, bias lab, quote-checker and number-check results (og.png = link-preview card)
├── debates/            one JSON per ticker, plus variants/ for each experiment
├── results/            saved bias, judge, repeat-draw, claim-support and number-check results
├── docs/               FINDINGS.md, the demo GIF, tour/ (site screenshots) and the SVGs used here
├── tests/              220 pytest tests, none call an API
├── scripts/            check_key.py, label.html (hand-labelling page), record_walkthrough.py (re-records the GIF and tour/)
├── data/               cached filings and extracted text (git-ignored)
└── .github/workflows/  tests.yml (pytest on PRs and pushes), pages.yml (deploy site)
```

Tested on AAPL, ADBE, AMD, AMZN, COST, CRM, GOOGL, KO, META, MSFT, NFLX, NKE, NVDA, PEP, TSLA and WMT.

## Development

- **Tests never call an API.** `python -m pytest` runs the whole suite offline. The debate loop is tested against a fake model ([`tests/test_debate_loop.py`](tests/test_debate_loop.py)).
- **CI** runs pytest on Python 3.11 and 3.13 for every pull request and every push to `main`. `main` cannot be force-pushed or deleted.
- **The pictures are generated.** `python scripts/record_walkthrough.py` re-records `docs/demo.gif` and `docs/tour/` from the real site, so they cannot drift from the page. It needs `pip install playwright pillow` (not in `requirements.txt`). The Replay runs on a fake clock, so the timing does not depend on the machine.
- **Rules before runs.** Thresholds for the bias experiments are constants in [`bias.py`](bias.py), committed before the paid run. `python debate.py` writes to `debates/scratch/` (git-ignored), never over the committed debates.

<div align="right"><sub><a href="#bull-vs-bear">↑ Back to top</a></sub></div>

## Known limitations

- **Banks and some other filers** (for example JPM) incorporate MD&A by reference from a separate exhibit, so there is no MD&A in the 10-K body. `fetch.py` raises a clear error when a section is under 500 words instead of returning junk.
- **ETFs and foreign filers** have no 10-K, so the lookup raises an error.
- Section extraction uses regular expressions, so unusual layouts may need pattern tweaks.
- **Small samples.** Sixteen companies, mostly one draw each; treat every percentage as a rough estimate.
- **Mostly same-family judging.** The debaters and two of the three judges are Claude models. The one non-Claude judge is a single model on a single draw, and its result was inconclusive.
- **Dollar amounts are checked, percentages and claims are not.** `xbrl.py` confirms that an amount exists in the filing's tagged data or text. It does not check percentages or growth rates, and a match means a fact with that value exists, not that it is the right one for the sentence ([finding 8](docs/FINDINGS.md#8-the-dollar-amounts-the-analysts-wrote-mostly-exist-in-the-filing-and-a-match-proves-more-the-more-digits-it-shows)).
- **About 1 in 10 dollar amounts is not confirmed.** 27 of 423 (6%) were not found, and 14 (3%) matched only an earlier year's tagged fact. The 27 are 12 distinct figures, and all 12 were found in the filing text by hand: table rows, or sentences with no scale word. 15 of the 27 are free cash flow, which each company defines itself and which is not tagged ([finding 8](docs/FINDINGS.md#8-the-dollar-amounts-the-analysts-wrote-mostly-exist-in-the-filing-and-a-match-proves-more-the-more-digits-it-shows)).
- **A verified quote proves the words are in the filing, not that they support the claim.** The model check for that failed its own test ([finding 7](docs/FINDINGS.md#7-a-model-check-of-does-the-quote-support-the-claim-did-not-pass-its-own-test)).

<div align="right"><sub><a href="#bull-vs-bear">↑ Back to top</a></sub></div>

## Roadmap

- [x] Ticker to CIK lookup, 10-K download, section extraction
- [x] Bull and bear agents, judge with a scoring rubric, cost logging
- [x] Citation checker with exact, fuzzy and number rules
- [x] Judge bias tests: listing order, speaking order, judge model
- [x] Interactive static site with debate Replay, deployed to GitHub Pages
- [x] Tests in CI, MIT license, `main` protected against force-push and deletion
- [x] Repeat each debate 5 times (Phase D); input-balance experiment (Phase C)
- [x] Model check of claim support against hand labels (dropped: failed its pre-set rule)
- [x] A third judge from another family (Phase E): gpt-oss-120b, inconclusive
- [ ] More non-Claude judges, to say whether the spread is about size or family
- [x] Check dollar amounts against the SEC's structured (XBRL) data, with wrong-company and off-by-one controls
- [ ] Check percentages and growth rates too (needs two facts and a formula)
- [ ] Redo the claim-support test with more pairs and a second labeller
- [ ] Repeat the bear-first setup and the Sonnet judging the same way
- [ ] Refresh debates when a new 10-K appears

## License

[MIT](LICENSE).
