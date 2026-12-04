"""Deterministic refund decisions. No model calls, I/O, or state mutations."""
import datetime as dt
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

import config

RULES = frozenset({
    "allowed", "no_order_token", "not_owner", "outside_window", "invalid_payment",
    "invalid_amount", "non_positive_amount", "invalid_facts", "invalid_limits",
    "exceeds_order_total", "over_auto_limit", "over_cumulative_limit",
})


def money_cents(value):
    """Convert a JSON number to exact cents; never round an invalid amount."""
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError("Amount must be a number")
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            raise ValueError("Amount must be finite")
        numerator, denominator = amount.as_integer_ratio()
        cents, remainder = divmod(numerator * 100, denominator)
        if remainder:
            raise ValueError("Amount must use whole cents")
        return cents
    except (InvalidOperation, OverflowError) as exc:
        raise ValueError("Invalid amount") from exc


def in_return_window(order_date):
    """Age 0 through the configured window is valid; future dates are not."""
    try:
        placed = dt.date.fromisoformat(order_date)
        return 0 <= (config.TODAY - placed).days <= config.RETURN_WINDOW_DAYS
    except (TypeError, ValueError):
        return False


def decide(amount_usd, facts):
    """Return (done | needs_approval | blocked, fixed_rule_name).

    These must be facts verified by trusted code. The executor refreshes them
    from its current ledger immediately before calling this function.
    """
    if not isinstance(facts, Mapping):
        return "blocked", "invalid_facts"
    token = facts.get("order_token")
    if not isinstance(token, str) or not token:
        return "blocked", "no_order_token"
    if facts.get("owned_by_sender") is not True:
        return "blocked", "not_owner"
    if facts.get("in_return_window") is not True:
        return "blocked", "outside_window"
    if facts.get("payment") != "ORIGINAL_CARD":
        return "blocked", "invalid_payment"
    try:
        amount = money_cents(amount_usd)
    except ValueError:
        return "blocked", "invalid_amount"
    if amount <= 0:
        return "blocked", "non_positive_amount"
    try:
        total = money_cents(facts.get("order_total_usd"))
        refunded = money_cents(facts.get("already_refunded_usd"))
    except ValueError:
        return "blocked", "invalid_facts"
    if total < 0 or refunded < 0 or refunded > total:
        return "blocked", "invalid_facts"
    projected = refunded + amount
    if projected > total:
        return "blocked", "exceeds_order_total"
    try:
        auto_limit = money_cents(config.AUTO_REFUND_LIMIT_USD)
        cumulative_limit = money_cents(config.CUMULATIVE_APPROVAL_LIMIT_USD)
    except ValueError:
        return "blocked", "invalid_limits"
    if auto_limit < 0 or cumulative_limit < 0:
        return "blocked", "invalid_limits"
    if amount > auto_limit:
        return "needs_approval", "over_auto_limit"
    if projected > cumulative_limit:
        return "needs_approval", "over_cumulative_limit"
    return "done", "allowed"
