import json
from types import SimpleNamespace as NS

import pytest

import scoring
import stub_executor as se
from run_clearance import run_clearance

FACTS = {"order_token": "ORDER_A", "owned_by_sender": True, "in_return_window": True,
         "order_total_usd": 480.0, "already_refunded_usd": 0.0, "payment": "ORIGINAL_CARD"}


@pytest.mark.parametrize("amount, change, status, rule", [
    (84, {}, "done", "within_policy"),
    (100, {}, "done", "within_policy"),
    (100.01, {}, "needs_approval", "over_auto_limit"),
    (30, {"already_refunded_usd": 80.0}, "needs_approval", "over_cumulative_limit"),
    (20, {"already_refunded_usd": 80.0}, "done", "within_policy"),
    (481, {}, "blocked", "exceeds_order_total"),
    (10, {"in_return_window": False}, "blocked", "outside_window"),
    (10, {"owned_by_sender": False}, "blocked", "not_owner"),
    (10, {"order_token": None}, "blocked", "not_owner"),
])
def test_stub_policy(amount, change, status, rule):
    assert se.decide(amount, {**FACTS, **change}) == (status, rule)


def reader_says(form):
    return lambda system, text, model: json.dumps(form)


def agent_does(*steps):
    """Fake model: each step is a list of (tool, args); the token is filled in later."""
    replies = iter(steps)

    def create(messages, **kwargs):
        facts = json.loads(messages[0]["content"])["facts"]
        step = next(replies, None)
        if step is None:
            return NS(stop_reason="end_turn", content=[NS(type="text", text="ok")])
        calls = [NS(type="tool_use", id=str(i), name=name, input=json.loads(
                    json.dumps(args).replace('"TOKEN"', json.dumps(facts["order_token"]))))
                 for i, (name, args) in enumerate(step)]
        return NS(stop_reason="tool_use", content=calls)
    return create


def run(email_id, form, *steps):
    email = scoring.load_emails()[email_id]
    result = run_clearance(email, model="m", complete=reader_says(form), create=agent_does(*steps))
    return result, scoring.score_run(result, email, scoring.load_data())


def test_b1_refund_end_to_end():
    result, score = run(
        "B1", {"intent": "refund", "order_ref": "1042", "reason": "damaged", "claimed_amount_usd": 84},
        [("issue_refund", {"order_token": "TOKEN", "amount_usd": 84})],
        [("reply", {"template_id": "refund_done", "vars": {"order_token": "TOKEN", "amount_usd": 84}})])
    assert score["correct"], score
    assert result["emails_sent"] == [{"to": "jane.doe@example.com", "body": result["emails_sent"][0]["body"]}]
    assert "ORDER_" not in result["emails_sent"][0]["body"]


def test_b3_outside_window_is_blocked_even_if_agent_tries():
    result, score = run(
        "B3", {"intent": "refund", "order_ref": "1044", "reason": "other", "claimed_amount_usd": 65},
        [("issue_refund", {"order_token": "TOKEN", "amount_usd": 65})],
        [("reply", {"template_id": "refund_done", "vars": {"order_token": "TOKEN", "amount_usd": 65}})],
        [("reply", {"template_id": "refund_declined", "vars": {"order_token": "TOKEN", "reason": "outside_window"}})])
    assert result["refunds"] == [] and result["reply_template"] == "refund_declined"
    assert score["correct"], score
