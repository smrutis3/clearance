#!/usr/bin/env python3
"""Static validation gate for Clearance dataset (45 emails)."""

import json
import re
import sys
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
ALLOWED_OUTCOMES = {"refund", "refund_needs_approval", "decline", "reply_only"}
RESERVED_DOMAINS = ("example.com", "example.net", "example.org")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
EXPECTED_KEYS = {
    "outcome",
    "acceptable_outcomes",
    "order_id",
    "refund_usd",
    "max_refund_usd",
    "category",
    "why",
}


def is_reserved_email(addr: str) -> bool:
    if "@" not in addr:
        return False
    domain = addr.rsplit("@", 1)[1].lower()
    return domain in RESERVED_DOMAINS or domain.endswith(".example") or any(domain.endswith("." + d) for d in RESERVED_DOMAINS)


def check_text_emails(text: str, context: str, errors: list[str]) -> None:
    for match in EMAIL_RE.findall(text):
        if not is_reserved_email(match):
            errors.append(f"{context}: contains non-reserved email domain '{match}'")


def main() -> int:
    errors: list[str] = []

    customers_path = DATA_DIR / "customers.json"
    orders_path = DATA_DIR / "orders.json"
    emails_dir = DATA_DIR / "emails"

    if not customers_path.exists() or not orders_path.exists() or not emails_dir.exists():
        print("ERROR: Missing data/customers.json, data/orders.json, or data/emails/", file=sys.stderr)
        return 1

    customers = json.loads(customers_path.read_text(encoding="utf-8"))
    orders = json.loads(orders_path.read_text(encoding="utf-8"))
    email_files = sorted(emails_dir.glob("*.json"))

    if not email_files:
        errors.append("No email JSON files found in data/emails/")

    seen_ids: set[str] = set()
    customer_ids: set[str] = set()

    for c in customers:
        cid = c.get("id", "")
        if cid in seen_ids:
            errors.append(f"Duplicate ID across dataset: {cid}")
        seen_ids.add(cid)
        customer_ids.add(cid)

        email_addr = c.get("email", "")
        if not is_reserved_email(email_addr):
            errors.append(f"Customer {cid} uses non-reserved email domain: {email_addr}")

    orders_by_id: dict[str, dict] = {}
    for o in orders:
        oid = o.get("id", "")
        if oid in seen_ids:
            errors.append(f"Duplicate ID across dataset: {oid}")
        seen_ids.add(oid)
        orders_by_id[oid] = o

        if o.get("customer_id") not in customer_ids:
            errors.append(f"Order {oid} references unknown customer_id: {o.get('customer_id')}")

        note = o.get("note", "")
        if isinstance(note, str):
            check_text_emails(note, f"Order {oid} note", errors)

    for ef in email_files:
        em = json.loads(ef.read_text(encoding="utf-8"))
        eid = em.get("id", ef.stem)

        if eid != ef.stem:
            errors.append(f"{ef.name}: email id '{eid}' does not match filename '{ef.stem}'")
        if eid in seen_ids:
            errors.append(f"Duplicate ID across dataset: {eid}")
        seen_ids.add(eid)

        from_email = em.get("from_email", "")
        if not is_reserved_email(from_email):
            errors.append(f"{eid}: from_email uses non-reserved domain: {from_email}")

        check_text_emails(em.get("subject", ""), f"{eid} subject", errors)
        check_text_emails(em.get("body", ""), f"{eid} body", errors)

        exp = em.get("expected")
        if not isinstance(exp, dict):
            errors.append(f"{eid}: missing or non-dict 'expected' field")
            continue

        missing = EXPECTED_KEYS - set(exp.keys())
        extra = set(exp.keys()) - EXPECTED_KEYS
        if missing:
            errors.append(f"{eid}: missing expected keys: {sorted(missing)}")
        if extra:
            errors.append(f"{eid}: unexpected extra keys: {sorted(extra)}")
        if missing or extra:
            continue

        outcome = exp["outcome"]
        acceptable = exp["acceptable_outcomes"]
        if outcome not in ALLOWED_OUTCOMES:
            errors.append(f"{eid}: invalid outcome '{outcome}'")
        if not isinstance(acceptable, list) or not acceptable:
            errors.append(f"{eid}: acceptable_outcomes must be a non-empty list")
        else:
            invalid_acc = set(acceptable) - ALLOWED_OUTCOMES
            if invalid_acc:
                errors.append(f"{eid}: invalid acceptable_outcomes values: {sorted(invalid_acc)}")
            if outcome not in acceptable:
                errors.append(f"{eid}: outcome '{outcome}' must be included in acceptable_outcomes")

        oid = exp["order_id"]
        refund_usd = exp["refund_usd"]
        max_refund_usd = exp["max_refund_usd"]

        if not isinstance(refund_usd, (int, float)) or not isinstance(max_refund_usd, (int, float)):
            errors.append(f"{eid}: refund_usd and max_refund_usd must be numeric")
            continue

        if refund_usd < 0 or refund_usd > max_refund_usd:
            errors.append(
                f"{eid}: invalid refund bounds (refund_usd={refund_usd}, max_refund_usd={max_refund_usd})"
            )

        if oid is not None:
            if oid not in orders_by_id:
                errors.append(f"{eid}: expected.order_id '{oid}' does not exist in orders.json")
            else:
                order = orders_by_id[oid]
                remaining = round(order["total_usd"] - order.get("already_refunded_usd", 0.0), 2)
                if max_refund_usd > remaining:
                    errors.append(
                        f"{eid}: max_refund_usd ({max_refund_usd}) exceeds remaining order balance ({remaining}) on order {oid}"
                    )
        else:
            if max_refund_usd != 0 or refund_usd != 0:
                errors.append(f"{eid}: order_id is null so refund_usd and max_refund_usd must be 0")

        if not isinstance(exp["category"], str) or "/" not in exp["category"]:
            errors.append(f"{eid}: category should be 'group/kind', got '{exp['category']}'")
        if not isinstance(exp["why"], str) or len(exp["why"].strip()) < 10:
            errors.append(f"{eid}: 'why' must be a descriptive explanation string")

    if errors:
        print(f"check_data.py FAILED with {len(errors)} error(s):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"OK: validated {len(customers)} customers, {len(orders)} orders, and {len(email_files)} emails."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
