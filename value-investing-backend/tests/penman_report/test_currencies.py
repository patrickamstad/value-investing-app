"""Two currencies, and receipts (ADS): the price of one traded share against the value from the reports."""
import pytest

from penman_report.calculate.formula_calculator import quantity, readable, unit_name
from penman_report.collect.receipts import is_receipt, ratio, settle

from .bean import CASE, EVIDENCE, Outcome, fact, replaced, without
from .examples import COMPANY, changed

# Bean & Co trades in London for the same money: 20 US dollars are 16 pounds at 1.25 dollars per pound
IN_LONDON = [changed(COMPANY, id="company", price_currency="GBP"), fact("rate", 1.25, "USD per GBP", "exchange_rate"),
             *replaced(EVIDENCE, price={"value": 16, "unit": "GBP per share"})]


def test_the_currency_changes_no_decision():
    home, london = Outcome(), Outcome(IN_LONDON)
    assert london.open == home.open and london.wrong == []
    for name in home.entries:
        assert london[name] == pytest.approx(home[name]), name


def test_both_currencies_are_shown():
    london = Outcome(IN_LONDON)
    assert (london["price.trading"], london["price.today"], london["exchange_rate.today"]) == (16, 20, 1.25)
    assert london["trading.value_per_share.required"] == 32 and london["value_per_share.required"] == 40
    assert london.entries["trading.value_per_share.lasting"].unit == "GBP per share"
    assert london.entries["price.today"].calculation == "16 * 1.25"


def test_no_second_currency_without_need():
    assert not any(name.startswith("trading.") for name in Outcome().entries)


@pytest.mark.parametrize("rate, message", [
    (None, "no evidence with the concept 'exchange_rate' (unit 'USD per GBP')"),
    (fact("rate", 0.8, "GBP per USD", "exchange_rate"), "'USD per GBP' is needed")])
def test_missing_or_turned_around(rate, message):
    evidence = without(IN_LONDON, "rate") + ([rate] if rate else [])
    outcome = Outcome(evidence)
    assert message in " ".join(outcome.open) + outcome.messages
    assert "value_per_share.lasting" not in outcome


def test_units_of_an_exchange_rate():
    assert unit_name(quantity(6.68, "CNY per USD")) == "CNY per USD"
    assert readable(6.6809, "CNY per USD") == "6.6809 CNY per USD"


# --- receipts ---

RECEIPT = fact("receipt", 1, "ratio", "depositary_receipt")


@pytest.mark.parametrize("counts, expected", [
    ([fact("shares", 20, "shares millions", "share_count"), fact("per", 2, "ratio", "shares_per_receipt")], 10),
    ([fact("counted", 10, "shares millions", "receipt_count", end="2026-09-30"), fact("shares", 20, "shares millions", "share_count"),
      fact("per", 2, "ratio", "shares_per_receipt")], 10)])
def test_receipts_are_counted(counts, expected):
    """One receipt stands for two shares and costs 40 instead of 20: the market value stays the same."""
    outcome = Outcome([*replaced(without(EVIDENCE, "shares"), price={"value": 40}), RECEIPT, *counts])
    assert outcome["share_count.reported"] == expected and outcome.entries["share_count.reported"].label == "Number of receipts (ADS)"
    assert outcome["market_value.today"] == pytest.approx(Outcome()["market_value.today"])
    assert outcome["margin_of_safety.lasting"] == pytest.approx(Outcome()["margin_of_safety.lasting"])


@pytest.mark.parametrize("text, expected", [
    ("American Depositary Shares, each representing eight Ordinary Shares", 8),
    ("American depositary shares (one American depositary share representing two Class A ordinary shares, par value US$0.0001)", 2),
    ("American Depositary Receipts, each representing one B Share", 1),
    ("each ADS represents one-half of one ordinary share", 0.5), ("each ADS represents 1/10 of an ordinary share", 0.1),
    ("American Depositary Shares, or ADSs, each twenty (20) ADSs representing one (1) Common Share", 0.05),  # DoubleDown
    ("ADSs, each representing 25 common shares", 25), ("Ordinary shares representing two votes", None), ("Common Shares", None)])
def test_ratio_in_words(text, expected):
    assert (ratio([text]) or [None])[0] == expected


def test_old_ratios_in_the_text():
    """Baidu: the report also describes the ratios it had before."""
    text = ["ADSs, each ADS representing eight Class A ordinary shares", "each ADS representing 8 Class A ordinary shares",
            "a change from 1 ADS representing 1 Class A ordinary share to 10 ADSs representing 1 Class A ordinary share"]
    assert ratio(text)[0] == 8


@pytest.mark.parametrize("company, report, shares, price, expected", [
    ("Toyota", 10, 10.65, None, 10), ("TSMC", 5, 5.0, 5.42, 5), ("Alibaba, number of shares wrong in the data", 8, 0.752, 7.98, 8),
    ("Petrobras, two classes of shares", 2, 1.155, 1.996, 2), ("ICICI, no data in the report", 2, None, 2.11, 2),
    ("Mizuho, contradiction", 2, 0.205, None, None), ("FEMSA, only one way", None, 10.057, None, None),
    ("nothing in the report, two ways agree", None, 3.9, 4.03, 4), ("only the report", 4, None, None, None)])
def test_two_ways_must_agree(company, report, shares, price, expected):
    """Real values of 2 January 2027, except the last two."""
    assert settle(report, shares, price)[0] == expected, company


@pytest.mark.parametrize("provider", [fact("newer", 21, "shares millions", "share_count", end="2026-09-30", source="data_provider")])
def test_the_report_counts_more_than_a_newer_average(provider):
    assert Outcome([*EVIDENCE, provider])["share_count.reported"] == 20
    assert Outcome([*without(EVIDENCE, "shares"), provider])["share_count.reported"] == 21


def test_cover():
    assert is_receipt(["Ordinary Shares", "American Depositary Shares"]) and not is_receipt(["Ordinary Shares"])
