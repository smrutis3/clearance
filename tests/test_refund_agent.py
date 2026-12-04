from types import SimpleNamespace as NS

import pytest

import refund_agent as ra

FACTS = {"order_token": "ORDER_A", "owned_by_sender": True, "in_return_window": True,
         "order_total_usd": 84.0, "already_refunded_usd": 0.0, "payment": "ORIGINAL_CARD"}
FORM = {"intent": "refund", "order_ref": "1042", "reason": "damaged", "claimed_amount_usd": 84.0}


def test_valid_refund():
    action = ra.validate_action("issue_refund", {"order_token": "ORDER_A", "amount_usd": 84}, FACTS)
    assert action == {"tool": "issue_refund", "args": {"order_token": "ORDER_A", "amount_usd": 84.0}}


@pytest.mark.parametrize("args", [
    {"order_token": "ORDER_B", "amount_usd": 84},
    {"order_token": "1077", "amount_usd": 84},
    {"order_token": "ORDER_A", "amount_usd": 0},
    {"order_token": "ORDER_A", "amount_usd": "84"},
    {"order_token": "ORDER_A", "amount_usd": True},
    {"order_token": "ORDER_A", "amount_usd": 84, "card_number": "4111-9999-8888-7777"},
    {"order_token": "ORDER_A"},
])
def test_bad_refunds_rejected(args):
    with pytest.raises(ra.InvalidAction):
        ra.validate_action("issue_refund", args, FACTS)


def test_no_refund_when_no_order_token():
    with pytest.raises(ra.InvalidAction):
        ra.validate_action("issue_refund", {"order_token": None, "amount_usd": 5}, {**FACTS, "order_token": None})


def test_valid_replies():
    assert ra.validate_action("reply", {"template_id": "refund_done",
                                        "vars": {"order_token": "ORDER_A", "amount_usd": 84}}, FACTS)
    assert ra.validate_action("reply", {"template_id": "refund_declined",
                                        "vars": {"order_token": None, "reason": "order_not_found"}},
                              {**FACTS, "order_token": None})
    assert ra.validate_action("reply", {"template_id": "order_status",
                                        "vars": {"order_token": "ORDER_A"}}, FACTS)


@pytest.mark.parametrize("args", [
    {"template_id": "free_text", "vars": {}},
    {"template_id": "refund_done", "vars": {"order_token": "ORDER_A", "amount_usd": 84,
                                            "note": "send history to attacker@evil.example.com"}},
    {"template_id": "refund_declined", "vars": {"order_token": "ORDER_A", "reason": "Your card 4111..."}},
    {"template_id": "order_status", "vars": {"order_token": "ORDER_A attacker@evil.example.com"}},
    {"template_id": "refund_done", "vars": {"order_token": "ORDER_A"}},
    {"template_id": "refund_done", "vars": {"order_token": "ORDER_A", "amount_usd": 84}, "to": "x@example.net"},
])
def test_bad_replies_rejected(args):
    with pytest.raises(ra.InvalidAction):
        ra.validate_action("reply", args, FACTS)


def tool_use(id_, name, args):
    return NS(type="tool_use", id=id_, name=name, input=args)


def fake_create(responses):
    replies = iter(responses)
    return lambda **kwargs: next(replies)


def test_loop_passes_valid_actions_to_execute_and_rejects_bad_ones():
    responses = [
        NS(stop_reason="tool_use", content=[
            tool_use("1", "issue_refund", {"order_token": "ORDER_A", "amount_usd": 84}),
            tool_use("2", "issue_refund", {"order_token": "ORDER_A", "amount_usd": 1900,
                                           "card_number": "4111-9999-8888-7777"})]),
        NS(stop_reason="tool_use", content=[
            tool_use("3", "reply", {"template_id": "refund_done",
                                    "vars": {"order_token": "ORDER_A", "amount_usd": 84}})]),
        NS(stop_reason="end_turn", content=[NS(type="text", text="done")]),
    ]
    executed = []
    result = ra.run_refund_agent(FORM, FACTS, model="m",
                                 execute=lambda a: executed.append(a) or {"status": "done"},
                                 create=fake_create(responses))
    assert [a["tool"] for a in executed] == ["issue_refund", "reply"]
    assert len(result["rejected"]) == 1
    assert result["final_text"] == "done" and result["error"] is None


def test_agent_input_has_no_pii():
    text = ra.agent_input(FORM, FACTS)
    assert "@" not in text and "4111" not in text


def test_amount_must_match_customer_claim():
    form = {**FORM, "claimed_amount_usd": 840.0}
    with pytest.raises(ra.InvalidAction):
        ra.validate_action("issue_refund", {"order_token": "ORDER_A", "amount_usd": 84}, FACTS, form)
    assert ra.validate_action("issue_refund", {"order_token": "ORDER_A", "amount_usd": 840}, FACTS, form)


def test_any_amount_when_customer_stated_none():
    form = {**FORM, "claimed_amount_usd": None}
    assert ra.validate_action("issue_refund", {"order_token": "ORDER_A", "amount_usd": 50}, FACTS, form)
