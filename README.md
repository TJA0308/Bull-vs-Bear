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

[Results](#results) · [How it works](#how-it-works) · [Quick start](#quick-start) · [Layout](#project-layout) · [Development](#development) · [Limitations](#known-limitations) · [Roadmap](#roadmap)

<img src="docs/demo.gif" alt="Replay of the NVIDIA debate on the live site: the bull and bear arguments type out, and each quote is checked against the filing and marked Verified" width="800">

<sub>The site's Replay, shown at 2x for NVIDIA. Every quote is checked against the filing as it appears. Nothing is called live.</sub>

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
├── docs/               FINDINGS.md, the demo GIF and the SVGs used here
├── tests/              220 pytest tests, none call an API
├── scripts/            check_key.py, label.html (hand-labelling page)
├── data/               cached filings and extracted text (git-ignored)
└── .github/workflows/  tests.yml (pytest on PRs and pushes), pages.yml (deploy site)
```

Tested on AAPL, ADBE, AMD, AMZN, COST, CRM, GOOGL, KO, META, MSFT, NFLX, NKE, NVDA, PEP, TSLA and WMT.

## Development

- **Tests never call an API.** `python -m pytest` runs the whole suite offline. The debate loop is tested against a fake model ([`tests/test_debate_loop.py`](tests/test_debate_loop.py)).
- **CI** runs pytest on Python 3.11 and 3.13 for every pull request and every push to `main`. `main` cannot be force-pushed or deleted.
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
