"""Seven demo scenarios on made-up data. Run: python scenarios.py

Each scenario adds its own new customers and history to the database, then
returns the event to score. So the same scenario can run many times.
"""
import itertools
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from engine import process

SCHEMA = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
DEMO_TIME = datetime(2026, 12, 28, 14, 30)
_run_number = itertools.count(1)


def new_db():
    # The API server and its tests use the database from different threads.
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.executescript(SCHEMA)
    return db


def iso(moment):
    return moment.isoformat(timespec="seconds")


def add_customer(db, cid, occupation="Salaried", income=60_000,
                 opened="2023-01-10T10:00:00", device=None, name=None):
    db.execute("INSERT INTO customers VALUES (?, ?, ?, ?)", (cid, name or f"Customer {cid}", occupation, income))
    db.execute("INSERT INTO accounts VALUES (?, ?, ?)", (f"ACC-{cid}", cid, opened))
    db.execute("INSERT INTO customer_devices VALUES (?, ?)", (cid, device or f"DEV-{cid}"))


def add_payee(db, account, payee, added_at):
    db.execute("INSERT INTO payees VALUES (?, ?, ?)", (account, payee, iso(added_at)))


def add_txn(db, sender, receiver, amount, ts, channel="UPI"):
    db.execute(
        "INSERT INTO transactions (from_account, to_account, amount, channel, ts) VALUES (?, ?, ?, ?, ?)",
        (sender, receiver, amount, channel, ts),
    )


def _regular_customer(db, now, name):
    """Someone who usually pays about Rs 10,000 to a payee saved long ago."""
    cid = f"R{next(_run_number)}"
    add_customer(db, cid, name=name)
    add_payee(db, f"ACC-{cid}", "ACC-LANDLORD", now - timedelta(days=700))
    for days_ago, amount in ((23, 9_000), (16, 10_000), (9, 11_000)):
        add_txn(db, f"ACC-{cid}", "ACC-LANDLORD", amount, iso(now - timedelta(days=days_ago)))
    return cid


def _payment(cid, payee, amount, now, device=None, **device_flags):
    return {
        "type": "payment", "customer_id": cid, "account_id": f"ACC-{cid}",
        "payee_account": payee, "amount": amount, "ts": iso(now),
        "device": {"id": device or f"DEV-{cid}", **device_flags},
    }


def normal_payment(db, now=DEMO_TIME):
    cid = _regular_customer(db, now, "Neha Kapoor")
    return _payment(cid, "ACC-LANDLORD", 10_000, now)


def genuine_large_payment(db, now=DEMO_TIME):
    cid = _regular_customer(db, now, "Vikram Rao")
    return _payment(cid, "ACC-LANDLORD", 200_000, now)


def scam_call(db, now=DEMO_TIME):
    cid = _regular_customer(db, now, "Asha Verma")
    add_payee(db, f"ACC-{cid}", "ACC-STRANGER", now - timedelta(minutes=10))
    return _payment(cid, "ACC-STRANGER", 200_000, now, remote_access=True, screen_share=True, on_call=True)


def mule_ring(db, now=DEMO_TIME):
    """Three mules share one phone. Five victims pay one of them, who forwards it."""
    run = next(_run_number)
    device = f"DEV-SHARED{run}"
    for i, name in enumerate(("Rohit Das", "Karan Gill", "Imran Shah"), start=1):
        add_customer(db, f"M{run}-{i}", "Student", 10_000, iso(now - timedelta(days=13)), device, name)
    for i in range(5):
        add_txn(db, f"ACC-VICTIM{run}-{i}", f"ACC-M{run}-1", 20_000, iso(now - timedelta(minutes=30 - i)))
    return _payment(f"M{run}-1", "ACC-BOSS", 95_000, now, device)


def structuring(db, now=DEMO_TIME):
    cid = f"S{next(_run_number)}"
    add_customer(db, cid, "Shop owner", 80_000, name="Ravi Menon")
    add_txn(db, None, f"ACC-{cid}", 49_000, iso(now - timedelta(hours=5)), "CASH")
    add_txn(db, None, f"ACC-{cid}", 48_500, iso(now - timedelta(hours=3)), "CASH")
    return {
        "type": "deposit", "customer_id": cid, "account_id": f"ACC-{cid}",
        "amount": 49_500, "ts": iso(now),
    }


def account_takeover(db, now=DEMO_TIME):
    """A thief logs in from their own rooted phone and pays a payee they just added."""
    cid = _regular_customer(db, now, "Meera Pillai")
    return _payment(cid, "ACC-UNKNOWN", 80_000, now, device="DEV-THIEF", rooted=True)


def high_risk_payee(db, now=DEMO_TIME):
    """The same takeover, but the money goes to an account already on the high-risk list."""
    cid = _regular_customer(db, now, "Sanjay Bose")
    db.execute("INSERT OR IGNORE INTO watchlist VALUES ('ACC-WATCHLIST')")
    return _payment(cid, "ACC-WATCHLIST", 80_000, now, device="DEV-THIEF", rooted=True)


SCENARIOS = {
    "Normal payment": normal_payment,
    "Genuine large payment": genuine_large_payment,
    "Scam call": scam_call,
    "Mule ring": mule_ring,
    "Structuring": structuring,
    "Account takeover": account_takeover,
    "High-risk payee": high_risk_payee,
}

if __name__ == "__main__":
    for name, build in SCENARIOS.items():
        db = new_db()
        result = process(db, build(db))
        print(f"\n{name}: {result['score']} -> {result['action']}")
        for r in result["reasons"]:
            print(f"   +{r['points']:<4}{r['id']}  {r['reason']}")
        print("   Alone:", ", ".join(f"{p} {s['score']} {s['action']}" for p, s in result["standalone"].items()))
