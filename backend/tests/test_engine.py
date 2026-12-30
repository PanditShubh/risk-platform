import pytest

from engine import CONFIG, action_for, evaluate, process
from scenarios import SCENARIOS, add_customer, add_txn, new_db
from signals import build_signals

# For each rule: signals that just trigger it, and signals that just miss it.
RULE_CASES = {
    "DEV-01": ({"remote_access": True}, {"remote_access": False}),
    "DEV-02": ({"screen_share": True, "on_call": True}, {"screen_share": True, "on_call": False}),
    "DEV-03": ({"rooted": True}, {"rooted": False}),
    "DEV-04": ({"unknown_device": True}, {"unknown_device": False}),
    "FRM-01": ({"new_payee": True}, {"new_payee": False}),
    "FRM-02": ({"amount_vs_average": 3}, {"amount_vs_average": 2.99}),
    "FRM-03": ({"payments_10min": 5}, {"payments_10min": 4}),
    "FRM-04": ({"night_payment": True}, {"night_payment": False}),
    "AML-01": ({"near_limit_deposits_24h": 3}, {"near_limit_deposits_24h": 2}),
    "AML-02": ({"pass_through_ratio": 0.8}, {"pass_through_ratio": 0.79}),
    "AML-03": ({"days_idle": 180, "amount": 50000}, {"days_idle": 180, "amount": 49999}),
    "AML-04": ({"payee_on_watchlist": True}, {"payee_on_watchlist": False}),
    "MUL-01": ({"senders_24h": 5}, {"senders_24h": 4}),
    "MUL-02": ({"customers_on_device": 3}, {"customers_on_device": 2}),
    "MUL-03": ({"account_age_days": 29, "credits_30d_vs_income": 5.1}, {"account_age_days": 30, "credits_30d_vs_income": 5.1}),
    "MUL-04": ({"expected_turnover_vs_income": 5.1}, {"expected_turnover_vs_income": 5}),
}


def test_library_has_16_rules_4_per_product_and_all_are_tested():
    products = [r["product"] for r in CONFIG["rules"]]
    assert {p: products.count(p) for p in products} == {"Device": 4, "FRM": 4, "AML": 4, "Mule": 4}
    assert {r["id"] for r in CONFIG["rules"]} == set(RULE_CASES)


@pytest.mark.parametrize("rule_id", RULE_CASES)
def test_rule_boundary(rule_id):
    hit, miss = RULE_CASES[rule_id]
    assert [r["id"] for r in evaluate(hit)["reasons"]] == [rule_id]
    assert evaluate(miss)["reasons"] == []


@pytest.mark.parametrize("score,action", [
    (0, "Allow"), (299, "Allow"), (300, "Alert"), (499, "Alert"), (500, "Step-up"),
    (699, "Step-up"), (700, "Hold"), (849, "Hold"), (850, "Block + Case"), (1000, "Block + Case"),
])
def test_score_bands(score, action):
    assert action_for(score) == action


@pytest.mark.parametrize("name,score,action,cases", [
    ("Normal payment", 0, "Allow", 0),
    ("Genuine large payment", 150, "Allow", 0),
    ("Scam call", 850, "Block + Case", 1),
    ("Mule ring", 1000, "Block + Case", 1),
    ("Structuring", 320, "Alert", 1),
    ("Account takeover", 550, "Step-up", 0),
    ("High-risk payee", 750, "Hold", 1),
])
def test_scenarios(name, score, action, cases):
    db = new_db()
    event = SCENARIOS[name](db)
    result = process(db, event)
    assert (result["score"], result["action"]) == (score, action)
    assert db.execute("SELECT COUNT(*) FROM cases").fetchone()[0] == cases


def test_no_single_product_would_stop_the_scam_call():
    db = new_db()
    result = process(db, SCENARIOS["Scam call"](db))
    assert {s["action"] for s in result["standalone"].values()} <= {"Allow", "Alert"}


def test_score_is_capped_at_1000():
    everything = {k: v for hit, _ in RULE_CASES.values() for k, v in hit.items()}
    assert evaluate(everything)["score"] == 1000


def test_database_signals_for_velocity_idle_and_watchlist():
    db = new_db()
    add_customer(db, "A")
    add_txn(db, "ACC-A", "ACC-X", 1_000, "2026-01-01T10:00:00")
    db.execute("INSERT INTO watchlist VALUES ('ACC-BAD')")
    event = {
        "type": "payment", "customer_id": "A", "account_id": "ACC-A", "payee_account": "ACC-BAD",
        "amount": 60_000, "ts": "2026-12-28T02:00:00", "device": {"id": "DEV-NEW"},
    }
    s = build_signals(db, event)
    assert s["days_idle"] >= 180 and s["payee_on_watchlist"] and s["night_payment"]
    assert s["unknown_device"] and s["new_payee"] and s["payments_10min"] == 1

    for minute in range(4):
        add_txn(db, "ACC-A", "ACC-X", 1_000, f"2026-12-28T01:5{minute + 1}:00")
    assert build_signals(db, event)["payments_10min"] == 5


def test_onboarding_event():
    db = new_db()
    add_customer(db, "S", "Student", 10_000)
    event = {
        "type": "onboarding", "customer_id": "S", "account_id": "ACC-S",
        "expected_monthly_turnover": 500_000, "ts": "2026-12-28T10:00:00", "device": {"id": "DEV-S"},
    }
    assert [r["id"] for r in process(db, event)["reasons"]] == ["MUL-04"]


def test_session_event():
    db = new_db()
    add_customer(db, "S")
    event = {
        "type": "session", "customer_id": "S", "account_id": "ACC-S",
        "ts": "2026-12-28T10:00:00", "device": {"id": "DEV-S", "remote_access": True, "rooted": True},
    }
    assert process(db, event)["action"] == "Alert"


@pytest.mark.parametrize("name,saved", [("Normal payment", 1), ("Scam call", 0)])
def test_only_released_payments_become_history(name, saved):
    db = new_db()
    event = SCENARIOS[name](db)
    before = db.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    process(db, event)
    assert db.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] - before == saved
