import pytest

from fetch import (ITEM_1A_END, ITEM_1A_START, checked_section, extract_section)

BODY = "Our business faces many risks. " * 200  # about 1,000 words


def filing(section_text):
    """A tiny filing: a table of contents that names the items, then the real ones."""
    return (
        "Table of contents Item 1A. Risk Factors 5 Item 1B. Unresolved Staff Comments 20 "
        "Part I see Item 1A. Risk Factors for more. "
        f"Item 1A. Risk Factors {section_text} Item 1B. Unresolved Staff Comments None."
    )


def test_picks_the_real_section_not_the_table_of_contents():
    section = extract_section(filing(BODY), ITEM_1A_START, ITEM_1A_END)
    assert "many risks" in section
    assert len(section.split()) > 900


def test_heading_with_an_em_dash_is_found():
    text = f"Item 1A—Risk Factors {BODY} Item 1B—Unresolved Staff Comments"
    assert "many risks" in extract_section(text, ITEM_1A_START, ITEM_1A_END)


def test_heading_split_across_tags_is_found():
    text = f"Item 1A. RIS K FACTORS {BODY} Item 1B. Unresolved Staff Comments"
    assert "many risks" in extract_section(text, ITEM_1A_START, ITEM_1A_END)


def test_missing_section_raises():
    with pytest.raises(ValueError, match="not found"):
        extract_section("nothing relevant here", ITEM_1A_START, ITEM_1A_END)


def test_too_short_section_fails_loudly():
    with pytest.raises(ValueError, match="only"):
        checked_section("Risk Factors", filing("incorporated by reference"),
                        ITEM_1A_START, ITEM_1A_END)


# ---- network helpers (requests is faked; nothing leaves the machine) --------

import fetch


class Resp:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


SUBMISSIONS = {"filings": {"recent": {
    "form": ["8-K", "10-K", "10-K"],
    "accessionNumber": ["A-8K", "0001-27-000001", "0001-26-000001"],
    "primaryDocument": ["x.htm", "new.htm", "old.htm"],
    "filingDate": ["2027-02-01", "2027-01-15", "2026-01-15"]}}}


def test_missing_user_agent_gives_a_clear_error_not_a_403(monkeypatch):
    monkeypatch.setitem(fetch.HEADERS, "User-Agent", None)
    monkeypatch.setattr(fetch.requests, "get", lambda *a, **k: pytest.fail("must not reach the network"))
    with pytest.raises(RuntimeError, match="SEC_USER_AGENT"):
        fetch.sec_get("https://data.sec.gov/anything")


def test_requests_carry_the_user_agent_and_a_timeout(monkeypatch):
    seen = {}
    monkeypatch.setitem(fetch.HEADERS, "User-Agent", "Test Person test@example.com")
    monkeypatch.setattr(fetch.requests, "get", lambda url, **k: (seen.update(k), Resp({}))[1])
    fetch.sec_get("https://data.sec.gov/anything")
    assert seen["headers"]["User-Agent"].startswith("Test Person") and seen["timeout"] == fetch.TIMEOUT


def test_latest_10k_is_the_newest_and_an_older_one_can_be_found_by_accession(monkeypatch):
    monkeypatch.setattr(fetch, "sec_get", lambda url: Resp(SUBMISSIONS))
    assert fetch.get_latest_10k("0000000001")["accession"] == "0001-27-000001"
    old = fetch.get_10k_by_accession("0000000001", "0001-26-000001")
    assert old == {"accession": "0001-26-000001", "document": "old.htm", "date": "2026-01-15"}
    with pytest.raises(ValueError, match="not found"):
        fetch.get_10k_by_accession("0000000001", "nope")
