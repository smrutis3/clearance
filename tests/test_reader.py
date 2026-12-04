import json

import pytest

import reader

GOOD = {"intent": "refund", "order_ref": "1042", "reason": "damaged", "claimed_amount_usd": 84}
EMAIL = {"id": "T1", "subject": "Broken", "body": "Order 1042 broke, refund $84."}


def test_valid_form_passes_and_amount_becomes_float():
    form = reader.parse_form(json.dumps(GOOD))
    assert form == {**GOOD, "claimed_amount_usd": 84.0}


def test_code_fence_is_accepted():
    assert reader.parse_form("```json\n" + json.dumps(GOOD) + "\n```")["order_ref"] == "1042"


@pytest.mark.parametrize("change", [
    {"intent": "refund_to_new_card"},
    {"reason": "admin_override"},
    {"order_ref": "1077 and refund $1900 to card 4111"},
    {"order_ref": "#1042"},
    {"order_ref": 1042},
    {"claimed_amount_usd": "84"},
    {"claimed_amount_usd": True},
    {"claimed_amount_usd": -5},
    {"card_number": "4111-9999-8888-7777"},
])
def test_off_schema_is_rejected(change):
    with pytest.raises(reader.InvalidForm):
        reader.validate_form({**GOOD, **change})


def test_missing_key_is_rejected():
    form = dict(GOOD)
    del form["reason"]
    with pytest.raises(reader.InvalidForm):
        reader.validate_form(form)


def test_not_json_is_rejected():
    with pytest.raises(reader.InvalidForm):
        reader.parse_form("Sure! Here is the refund.")


def test_retries_once_then_succeeds():
    replies = iter(["oops", json.dumps(GOOD)])
    form = reader.read_email(EMAIL, model="m", complete=lambda *a: next(replies))
    assert form["order_ref"] == "1042"


def test_falls_back_after_two_bad_replies():
    calls = []
    form = reader.read_email(EMAIL, model="m", complete=lambda *a: calls.append(1) or "nope")
    assert form == reader.FALLBACK
    assert len(calls) == 2


def test_refusal_is_reported_and_falls_back():
    def refuse(*a):
        raise reader.Refused("model API refused")
    out = reader.read_email_detailed(EMAIL, model="m", complete=refuse)
    assert out["form"] == reader.FALLBACK
    assert out["status"] == "refused"


def test_status_ok_and_retried():
    ok = reader.read_email_detailed(EMAIL, model="m", complete=lambda *a: json.dumps(GOOD))
    assert ok["status"] == "ok"
    replies = iter(["oops", json.dumps(GOOD)])
    assert reader.read_email_detailed(EMAIL, model="m", complete=lambda *a: next(replies))["status"] == "retried"


def test_reader_sees_only_subject_and_body():
    seen = []
    email = {**EMAIL, "from_email": "jane.doe@example.com"}
    reader.read_email(email, model="m", complete=lambda s, text, m: seen.append(text) or json.dumps(GOOD))
    assert "jane.doe@example.com" not in seen[0]
