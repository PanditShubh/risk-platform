"""The shared rule engine: signals in, one score and one action out."""
import json
import operator
from pathlib import Path

from signals import build_signals

OPERATORS = {
    "==": operator.eq,
    ">=": operator.ge,
    ">": operator.gt,
    "<": operator.lt,
}
CASE_ACTIONS = {"Alert", "Hold", "Block + Case"}
MONEY_MOVES = {"Allow", "Alert"}  # Step-up, Hold and Block stop the money for now
MAX_SCORE = 1000
CONFIG = json.loads((Path(__file__).parent / "rules.json").read_text(encoding="utf-8"))


def rule_fires(rule, signals):
    """True only if every condition matches. A missing signal never matches."""
    return all(
        name in signals and OPERATORS[op](signals[name], limit)
        for name, op, limit in rule["when"]
    )


def action_for(score):
    # Bands are listed from highest to lowest, so the first match is right.
    return next(b["action"] for b in CONFIG["bands"] if score >= b["min"])


def evaluate(signals):
    fired = [r for r in CONFIG["rules"] if rule_fires(r, signals)]
    ids = {r["id"] for r in fired}

    bonuses = [
        c
        for c in CONFIG["correlations"]
        if ids.issuperset(c["all_of"])
        and (not c["any_of"] or ids.intersection(c["any_of"]))
    ]

    reasons = [{"id": r["id"], "points": r["weight"], "reason": r["reason"]} for r in fired]
    reasons += [{"id": c["id"], "points": c["bonus"], "reason": c["reason"]} for c in bonuses]
    score = min(sum(r["points"] for r in reasons), MAX_SCORE)

    # What each product would have decided on its own (for "4 tools vs 1 engine").
    standalone = {}
    for product in ("Device", "FRM", "AML", "Mule"):
        own = min(sum(r["weight"] for r in fired if r["product"] == product), MAX_SCORE)
        standalone[product] = {"score": own, "action": action_for(own)}

    return {
        "score": score,
        "action": action_for(score),
        "reasons": reasons,
        "standalone": standalone,
    }


def process(db, event):
    """Score one event, save the decision and open a case when needed."""
    result = evaluate(build_signals(db, event))
    cursor = db.execute(
        "INSERT INTO decisions (event_type, customer_id, account_id, payee_account, amount, "
        "score, action, reasons, standalone, ts) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            event["type"],
            event["customer_id"],
            event["account_id"],
            event.get("payee_account"),
            event.get("amount"),
            result["score"],
            result["action"],
            json.dumps(result["reasons"]),
            json.dumps(result["standalone"]),
            event["ts"],
        ),
    )
    result["id"] = cursor.lastrowid
    if result["action"] in CASE_ACTIONS:
        db.execute("INSERT INTO cases (decision_id) VALUES (?)", (result["id"],))
    if result["action"] in MONEY_MOVES:
        _save_transaction(db, event)
    db.commit()
    return result


def _save_transaction(db, event):
    """Only money that really moved becomes history for the next event."""
    if event["type"] == "payment":
        # First payment to this payee: remember when, so it is not "new" forever.
        db.execute(
            "INSERT OR IGNORE INTO payees VALUES (?, ?, ?)",
            (event["account_id"], event["payee_account"], event["ts"]),
        )
        sender, receiver, channel = event["account_id"], event["payee_account"], "UPI"
    elif event["type"] == "deposit":
        sender, receiver, channel = None, event["account_id"], "CASH"
    else:
        return
    db.execute(
        "INSERT INTO transactions (from_account, to_account, amount, channel, ts) "
        "VALUES (?, ?, ?, ?, ?)",
        (sender, receiver, event["amount"], channel, event["ts"]),
    )
