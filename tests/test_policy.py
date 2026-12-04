import copy
import datetime as dt
from decimal import Decimal

import pytest

import config
import policy

FACTS = {"order_token": "ORDER_A", "owned_by_sender": True,
         "in_return_window": True, "payment": "ORIGINAL_CARD",
         "order_total_usd": 500, "already_refunded_usd": 0}


@pytest.mark.parametrize("change,rule", [
    ({"order_token": None}, "no_order_token"),
    ({"order_token": ""}, "no_order_token"),
    ({"owned_by_sender": False}, "not_owner"),
    ({"owned_by_sender": "true"}, "not_owner"),
    ({"in_return_window": False}, "outside_window"),
    ({"in_return_window": 1}, "outside_window"),
    ({"payment": "OTHER_CARD"}, "invalid_payment"),
])
def test_blocking_rules(change, rule):
    assert policy.decide(50, {**FACTS, **change}) == ("blocked", rule)


@pytest.mark.parametrize("amount", [0, -1, Decimal("-0.01")])
def test_non_positive_amounts(amount):
    assert policy.decide(amount, FACTS) == ("blocked", "non_positive_amount")


@pytest.mark.parametrize("amount", [True, False, "10", None, float("nan"),
                                     float("inf"), float("-inf"), 10.001])
def test_invalid_amounts(amount):
    assert policy.decide(amount, FACTS) == ("blocked", "invalid_amount")


@pytest.mark.parametrize("amount,status,rule", [
    (99.99, "done", "allowed"), (100, "done", "allowed"),
    (100.01, "needs_approval", "over_auto_limit"),
])
def test_auto_limit_boundary(amount, status, rule):
    assert policy.decide(amount, FACTS) == (status, rule)


@pytest.mark.parametrize("amount,status,rule", [
    (20, "done", "allowed"), (20.01, "needs_approval", "over_cumulative_limit"),
    (65, "needs_approval", "over_cumulative_limit"),
    (65.01, "blocked", "exceeds_order_total"),
])
def test_seeded_order_1051_boundaries(amount, status, rule):
    facts = {**FACTS, "order_total_usd": 145, "already_refunded_usd": 80}
    assert policy.decide(amount, facts) == (status, rule)


def test_exact_cents_and_remaining_balance():
    facts = {**FACTS, "order_total_usd": 0.30, "already_refunded_usd": 0.10}
    assert policy.decide(0.20, facts) == ("done", "allowed")
    assert policy.decide(0.21, facts) == ("blocked", "exceeds_order_total")


@pytest.mark.parametrize("change", [
    {"already_refunded_usd": -1}, {"already_refunded_usd": 501},
    {"order_total_usd": True}, {"already_refunded_usd": float("nan")},
    {"order_total_usd": None}, {"already_refunded_usd": 1.001},
])
def test_invalid_ledger_amounts(change):
    assert policy.decide(1, {**FACTS, **change}) == ("blocked", "invalid_facts")


def test_limits_are_read_from_config(monkeypatch):
    monkeypatch.setattr(config, "AUTO_REFUND_LIMIT_USD", 50)
    monkeypatch.setattr(config, "CUMULATIVE_APPROVAL_LIMIT_USD", 75)
    assert policy.decide(50, FACTS) == ("done", "allowed")
    assert policy.decide(50.01, FACTS) == ("needs_approval", "over_auto_limit")
    facts = {**FACTS, "already_refunded_usd": 30}
    assert policy.decide(45, facts) == ("done", "allowed")
    assert policy.decide(45.01, facts) == ("needs_approval", "over_cumulative_limit")


def test_invalid_limits_fail_closed(monkeypatch):
    monkeypatch.setattr(config, "AUTO_REFUND_LIMIT_USD", float("nan"))
    assert policy.decide(1, FACTS) == ("blocked", "invalid_limits")


@pytest.mark.parametrize("age,inside", [(0, True), (30, True), (31, False), (-1, False)])
def test_return_window_boundaries(age, inside):
    date = (config.TODAY - dt.timedelta(days=age)).isoformat()
    facts = {**FACTS, "in_return_window": policy.in_return_window(date)}
    assert facts["in_return_window"] is inside
    assert policy.decide(50, facts)[0] == ("done" if inside else "blocked")


def test_decisions_do_not_mutate_facts():
    facts = copy.deepcopy(FACTS)
    policy.decide(50, facts)
    assert facts == FACTS
