"""Makes a stream of believable bank events for the live demo.

It keeps its own clock, so a demo gives the same kind of day at any real time.
"""
import random
from datetime import datetime, timedelta

from engine import process
from scenarios import SCENARIOS, add_customer, add_payee, add_txn, iso, new_db

PEOPLE = [
    ("Priya Nair", "Salaried", 70_000), ("Arjun Mehta", "Salaried", 90_000),
    ("Sunita Joshi", "Teacher", 45_000), ("Deepak Yadav", "Shop owner", 60_000),
    ("Fatima Khan", "Doctor", 150_000), ("Gurpreet Singh", "Farmer", 40_000),
    ("Lakshmi Iyer", "Retired", 35_000), ("Manoj Patil", "Driver", 28_000),
    ("Ritu Sharma", "Designer", 65_000), ("Joseph D'Souza", "Chef", 50_000),
]
FRAUD_SCENARIOS = ["Scam call", "Mule ring", "Structuring", "Account takeover", "High-risk payee"]
FRAUD_SHARE = 0.06  # chance that the next live event is a planted fraud


class Simulator:
    def __init__(self, seed=None):
        self.random = random.Random(seed)
        self.db = new_db()
        self.clock = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
        self.new_customers = 0
        for number, (name, occupation, income) in enumerate(PEOPLE):
            self._add_person(f"P{number}", name, occupation, income)
        self.db.execute("INSERT INTO watchlist VALUES ('ACC-WATCHLIST')")
        self.db.commit()

    def _add_person(self, cid, name, occupation, income):
        add_customer(self.db, cid, occupation, income, name=name)
        account = f"ACC-{cid}"
        for payee in ("ACC-GROCER", "ACC-LANDLORD"):
            add_payee(self.db, account, payee, self.clock - timedelta(days=400))
        for days_ago in (20, 13, 6):
            add_txn(self.db, account, "ACC-GROCER", income // 10, iso(self.clock - timedelta(days=days_ago)))

    def tick(self):
        """Move the clock on. The bank's day runs from 10:00 to 20:00."""
        self.clock += timedelta(seconds=self.random.randint(20, 90))
        if self.clock.hour >= 20:
            self.clock = (self.clock + timedelta(days=1)).replace(hour=10, minute=0)
        return self.clock

    def run_scenario(self, name):
        event = SCENARIOS[name](self.db, self.tick())
        return process(self.db, event)

    def next(self):
        if self.random.random() < FRAUD_SHARE:
            return self.run_scenario(self.random.choice(FRAUD_SCENARIOS))
        self.tick()
        make = self.random.choices(
            [self._payment, self._session, self._deposit, self._onboarding], [70, 18, 7, 5]
        )[0]
        return process(self.db, make())

    # --- everyday events ---------------------------------------------------

    def _chance(self, percent):
        return self.random.random() * 100 < percent

    def _event(self, kind, cid, **extra):
        return {"type": kind, "customer_id": cid, "account_id": f"ACC-{cid}", "ts": iso(self.clock), **extra}

    def _pick_person(self):
        number = self.random.randrange(len(PEOPLE))
        return f"P{number}", PEOPLE[number][2]

    def _phone(self, cid):
        return {"id": f"DEV-{cid}", "rooted": self._chance(4), "on_call": self._chance(5)}

    def _payment(self):
        cid, income = self._pick_person()
        amount = income // 10 * self.random.uniform(0.4, 1.6)
        if self._chance(8):
            amount *= 4
        payee = self.random.choice(["ACC-GROCER", "ACC-LANDLORD"])
        if self._chance(12):
            payee = f"ACC-{self.random.randint(100_000, 999_999)}"  # never saved, so new
        elif self._chance(2):
            payee = "ACC-WATCHLIST"
        return self._event("payment", cid, payee_account=payee, amount=int(round(amount, -1)), device=self._phone(cid))

    def _session(self):
        cid, _ = self._pick_person()
        return self._event("session", cid, device={**self._phone(cid), "remote_access": self._chance(6)})

    def _deposit(self):
        cid, income = self._pick_person()
        return self._event("deposit", cid, amount=self.random.randint(2, max(3, income // 5_000)) * 1_000)

    def _onboarding(self):
        self.new_customers += 1
        cid, income = f"N{self.new_customers}", self.random.randint(15, 80) * 1_000
        add_customer(self.db, cid, "Salaried", income, iso(self.clock), name=f"New customer {self.new_customers}")
        turnover = income * (8 if self._chance(15) else 1)
        return self._event("onboarding", cid, expected_monthly_turnover=turnover, device={"id": f"DEV-{cid}"})
