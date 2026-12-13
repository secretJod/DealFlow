"""Fast unit tests for the buy/sell tie-breaker (no model needed)."""
import pytest

from intent_rules import disambiguate


@pytest.mark.parametrize("text", [
    "sell my macbook", "I want to put my bike up for sale", "what price should I ask for my bicycle",
    "how much would my 2019 macbook pro fetch", "how much can I get for my old phone",
])
def test_sell_wording_wins_over_buy(text):
    assert disambiguate(text, "product_search") == "selling_help"


@pytest.mark.parametrize("text", [
    "Show me iPhones under 50000", "do you sell headphones", "looking to buy a dslr",
    "is anyone selling a drone", "can I get a cheap laptop", "any sofas available in Pune",
])
def test_buy_wording_wins_over_sell(text):
    assert disambiguate(text, "selling_help") == "product_search"


def test_unmatched_clear_buy_request_is_rescued():
    assert disambiguate("Show me iPhones under 50000", None) == "product_search"


@pytest.mark.parametrize("intent", ["policy_search"])
def test_policy_is_never_overridden(intent):
    assert disambiguate("can I return my phone if I buy it", intent) == "policy_search"


def test_ambiguous_or_no_cue_keeps_router_answer():
    assert disambiguate("tell me a joke", None) is None
    assert disambiguate("bicycle", "product_search") == "product_search"
