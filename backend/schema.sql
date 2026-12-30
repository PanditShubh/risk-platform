-- Data model. All timestamps are ISO text, e.g. 2026-12-28T14:30:00

CREATE TABLE customers (
    id              TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    occupation      TEXT NOT NULL,
    monthly_income  INTEGER NOT NULL      -- declared at onboarding, in rupees
);

CREATE TABLE accounts (
    id          TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(id),
    opened_at   TEXT NOT NULL
);

-- Which customer uses which device. One device on many customers = mule signal.
CREATE TABLE customer_devices (
    customer_id TEXT NOT NULL REFERENCES customers(id),
    device_id   TEXT NOT NULL,
    PRIMARY KEY (customer_id, device_id)
);

-- Payees saved by an account.
CREATE TABLE payees (
    account_id    TEXT NOT NULL REFERENCES accounts(id),
    payee_account TEXT NOT NULL,
    added_at      TEXT NOT NULL,
    PRIMARY KEY (account_id, payee_account)
);

-- Counterparties the bank already considers high risk.
CREATE TABLE watchlist (
    account_id TEXT PRIMARY KEY
);

-- Money movement. from_account is NULL for a cash deposit.
CREATE TABLE transactions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    from_account TEXT,
    to_account   TEXT NOT NULL,
    amount       INTEGER NOT NULL CHECK (amount > 0),
    channel      TEXT NOT NULL,           -- UPI, IMPS, NEFT, CASH ...
    ts           TEXT NOT NULL
);

-- One row per event scored by the engine.
CREATE TABLE decisions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,             -- onboarding, session, payment, deposit
    customer_id TEXT NOT NULL REFERENCES customers(id),
    account_id TEXT NOT NULL,
    payee_account TEXT,                   -- payments only
    amount     INTEGER,                   -- payments and deposits only
    score      INTEGER NOT NULL CHECK (score BETWEEN 0 AND 1000),
    action     TEXT NOT NULL,
    reasons    TEXT NOT NULL,             -- JSON list of the rules that fired
    standalone TEXT NOT NULL,             -- JSON: what each product would decide alone
    ts         TEXT NOT NULL
);

-- Alert, Hold and Block + Case decisions become cases (product note, Figure 2).
CREATE TABLE cases (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    decision_id INTEGER NOT NULL REFERENCES decisions(id),
    status      TEXT NOT NULL DEFAULT 'OPEN',
    disposition TEXT                      -- FRAUD or GENUINE, set by the investigator
);
