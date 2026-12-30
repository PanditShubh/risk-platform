"""Turns a raw event plus database history into signals (simple named facts).

Rules never touch the database. They only read the signals built here.
Call build_signals BEFORE saving the event's own transaction, otherwise the
event would be counted twice.
"""
from datetime import datetime, timedelta

NEAR_LIMIT_MIN = 45_000
NEAR_LIMIT_MAX = 49_999
MIN_CREDITS_FOR_PASS_THROUGH = 10_000
MIN_HISTORY_FOR_AVERAGE = 3


def build_signals(db, event):
    now = datetime.fromisoformat(event["ts"])
    signals = {"amount": event.get("amount", 0)}
    signals.update(_device_signals(db, event))

    if event["type"] == "onboarding":
        signals["expected_turnover_vs_income"] = _ratio(
            event["expected_monthly_turnover"], _income(db, event["customer_id"])
        )
    if event["type"] in ("payment", "deposit"):
        signals.update(_account_signals(db, event, now))
    if event["type"] == "payment":
        signals.update(_payment_signals(db, event, now))
    if event["type"] == "deposit":
        signals["near_limit_deposits_24h"] = _near_limit_deposits(db, event, now)
    return signals


def _device_signals(db, event):
    device = event.get("device")
    if not device:
        return {}
    linked = db.execute(
        "SELECT 1 FROM customer_devices WHERE customer_id = ? AND device_id = ?",
        (event["customer_id"], device["id"]),
    ).fetchone()
    # Count this customer too, even if the device is not linked to them yet.
    others = _value(
        db,
        "SELECT COUNT(*) FROM customer_devices WHERE device_id = ? AND customer_id != ?",
        (device["id"], event["customer_id"]),
    )
    return {
        "remote_access": device.get("remote_access", False),
        "screen_share": device.get("screen_share", False),
        "on_call": device.get("on_call", False),
        "rooted": device.get("rooted", False),
        # A new customer has no linked device yet, so this is normal at onboarding.
        "unknown_device": linked is None and event["type"] != "onboarding",
        "customers_on_device": others + 1,
    }


def _account_signals(db, event, now):
    account = event["account_id"]
    opened = _value(db, "SELECT opened_at FROM accounts WHERE id = ?", (account,))
    last = _value(
        db,
        "SELECT MAX(ts) FROM transactions WHERE (from_account = ? OR to_account = ?) AND ts <= ?",
        (account, account, event["ts"]),
    )
    idle_since = datetime.fromisoformat(last or opened)
    credits_30d = _sum(db, "to_account", account, now - timedelta(days=30), now)
    if event["type"] == "deposit":
        credits_30d += event["amount"]
    return {
        "account_age_days": (now - datetime.fromisoformat(opened)).days,
        "days_idle": (now - idle_since).days,
        "credits_30d_vs_income": _ratio(credits_30d, _income(db, event["customer_id"])),
        "senders_24h": _value(
            db,
            "SELECT COUNT(DISTINCT from_account) FROM transactions "
            "WHERE to_account = ? AND ts > ? AND ts <= ?",
            (account, _iso(now - timedelta(hours=24)), event["ts"]),
        ),
    }


def _payment_signals(db, event, now):
    account, payee = event["account_id"], event["payee_account"]
    added = _value(
        db,
        "SELECT added_at FROM payees WHERE account_id = ? AND payee_account = ?",
        (account, payee),
    )
    count, average = db.execute(
        "SELECT COUNT(*), AVG(amount) FROM transactions "
        "WHERE from_account = ? AND ts > ? AND ts <= ?",
        (account, _iso(now - timedelta(days=90)), event["ts"]),
    ).fetchone()
    recent = _value(
        db,
        "SELECT COUNT(*) FROM transactions WHERE from_account = ? AND ts > ? AND ts <= ?",
        (account, _iso(now - timedelta(minutes=10)), event["ts"]),
    )
    hour_ago = now - timedelta(minutes=60)
    credits = _sum(db, "to_account", account, hour_ago, now)
    debits = _sum(db, "from_account", account, hour_ago, now) + event["amount"]
    return {
        # A payee that was never saved counts as new.
        "new_payee": added is None
        or now - datetime.fromisoformat(added) < timedelta(hours=24),
        "amount_vs_average": event["amount"] / average
        if count >= MIN_HISTORY_FOR_AVERAGE
        else 0,
        "payments_10min": recent + 1,
        "night_payment": now.hour < 5,
        "pass_through_ratio": debits / credits
        if credits >= MIN_CREDITS_FOR_PASS_THROUGH
        else 0,
        "payee_on_watchlist": _value(
            db, "SELECT COUNT(*) FROM watchlist WHERE account_id = ?", (payee,)
        )
        > 0,
    }


def _near_limit_deposits(db, event, now):
    earlier = _value(
        db,
        "SELECT COUNT(*) FROM transactions WHERE to_account = ? AND channel = 'CASH' "
        "AND amount BETWEEN ? AND ? AND ts > ? AND ts <= ?",
        (
            event["account_id"],
            NEAR_LIMIT_MIN,
            NEAR_LIMIT_MAX,
            _iso(now - timedelta(hours=24)),
            event["ts"],
        ),
    )
    return earlier + (NEAR_LIMIT_MIN <= event["amount"] <= NEAR_LIMIT_MAX)


# --- small helpers ---------------------------------------------------------

def _iso(moment):
    return moment.isoformat(timespec="seconds")


def _value(db, sql, args):
    row = db.execute(sql, args).fetchone()
    return row[0] if row else None


def _sum(db, column, account, start, end):
    # column is only ever a fixed name from this file, never user input
    return _value(
        db,
        f"SELECT COALESCE(SUM(amount), 0) FROM transactions "
        f"WHERE {column} = ? AND ts > ? AND ts <= ?",
        (account, _iso(start), _iso(end)),
    )


def _income(db, customer_id):
    return _value(db, "SELECT monthly_income FROM customers WHERE id = ?", (customer_id,))


def _ratio(amount, income):
    return amount / max(income, 1)
