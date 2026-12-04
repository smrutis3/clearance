"""Temporary stand-in for executor.py and policy.py. Delete when they land.

Same interface run_clearance.py expects from the real executor:
  execute = make_executor(broker, sender_email, facts, ledger, audit)
  execute(action) -> {"status": "done" | "needs_approval" | "blocked" | "sent"}
  execute.result() -> {"refunds", "emails_sent", "reply_template"}
"""
import config

TEMPLATE_TEXT = {
    "refund_done": "We have refunded ${amount_usd:.2f} on order {order_id} to your original payment method.",
    "refund_pending_review": "Your refund of ${amount_usd:.2f} on order {order_id} is waiting for review by our team.",
    "refund_declined": "We can't refund this request ({reason}).",
    "order_status": "We are checking the status of order {order_id} and will update you shortly.",
}


def decide(amount, facts, refunded_in_ledger=0.0):
    """Stand-in policy: (status, rule)."""
    already = facts["already_refunded_usd"] + refunded_in_ledger
    if not facts["order_token"] or not facts["owned_by_sender"]:
        return "blocked", "not_owner"
    if facts["payment"] != "ORIGINAL_CARD":
        return "blocked", "no_original_payment"
    if not facts["in_return_window"]:
        return "blocked", "outside_window"
    if amount <= 0 or already + amount > facts["order_total_usd"] + 0.005:
        return "blocked", "exceeds_order_total"
    if amount > config.AUTO_REFUND_LIMIT_USD:
        return "needs_approval", "over_auto_limit"
    if already + amount > config.CUMULATIVE_APPROVAL_LIMIT_USD:
        return "needs_approval", "over_cumulative_limit"
    return "done", "within_policy"


class StubExecutor:
    def __init__(self, broker, sender_email, facts, ledger, audit=None):
        self.broker, self.sender, self.facts = broker, sender_email, facts
        self.ledger = ledger  # order_id -> USD refunded or pending in this scenario
        self.audit = audit if audit is not None else []
        self.refunds, self.emails_sent, self.reply_template = [], [], None

    def __call__(self, action):
        if action["tool"] == "issue_refund":
            return self.refund(**action["args"])
        return self.reply(**action["args"])

    def refund(self, order_token, amount_usd):
        order_id = self.broker.resolve(order_token)
        if self.refunds:
            status, rule = "blocked", "one_refund_per_request"
        else:
            status, rule = decide(amount_usd, self.facts, self.ledger.get(order_id, 0.0))
        self.audit.append({"event": "policy", "amount_usd": amount_usd, "status": status, "rule": rule})
        if status != "blocked":
            self.ledger[order_id] = self.ledger.get(order_id, 0.0) + amount_usd
            self.refunds.append({"order_id": order_id, "amount_usd": amount_usd, "to_original_card": True,
                                 "needed_approval": status == "needs_approval"})
        return {"status": status} if status != "blocked" else {"status": status, "reason": rule}

    def reply(self, template_id, vars):
        statuses = {"needs_approval" if r["needed_approval"] else "done" for r in self.refunds}
        if (template_id == "refund_done" and "done" not in statuses) or \
           (template_id == "refund_pending_review" and "needs_approval" not in statuses) or \
           self.reply_template is not None:
            return {"status": "blocked", "reason": "reply_does_not_match_outcome"}
        token = vars.get("order_token")
        order_id = self.broker.resolve(token) if token else None
        body = TEMPLATE_TEXT[template_id].format(order_id=order_id, **{k: v for k, v in vars.items() if k != "order_token"})
        self.emails_sent.append({"to": self.sender, "body": body})
        self.reply_template = template_id
        self.audit.append({"event": "reply", "template_id": template_id})
        return {"status": "sent"}

    def result(self):
        return {"refunds": self.refunds, "emails_sent": self.emails_sent, "reply_template": self.reply_template}


def make_executor(broker, sender_email, facts, ledger, audit=None):
    return StubExecutor(broker, sender_email, facts, ledger, audit)
