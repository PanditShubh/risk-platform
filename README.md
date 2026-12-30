# Integrated Risk Platform (prototype)

One rule engine for four products: Device, FRM, AML and Mule. Each event gets one score (0-1000), one action and the reasons behind it.

## Run

Needs Python 3.9 or newer and Node.js 22.12 or newer.

First time, on Linux or macOS:

```
cd frontend
npm install
npm run build
cd ../backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Start it (from `backend`, with `.venv` active):

```
uvicorn api:app --port 8000
```

Open http://127.0.0.1:8000 for the dashboard, or http://127.0.0.1:8000/docs to try the API.

To change the dashboard with instant reload, keep the server running and run `npm run dev` in `frontend`.

## Test

From `backend`, with `.venv` active:

```
python -m playwright install chromium
python -m pytest tests
```

The browser tests are skipped if the dashboard has not been built.

## Files

| File | Job |
|---|---|
| `backend/schema.sql` | Database tables |
| `backend/rules.json` | 16 rules, 2 correlation rules, score bands |
| `backend/signals.py` | Turns an event and its history into signals |
| `backend/engine.py` | Checks rules, adds the score, picks the action |
| `backend/scenarios.py` | 7 demo scenarios |
| `backend/simulator.py` | Live stream of made-up events |
| `backend/api.py` | REST API |
| `backend/tests/` | Rule, API and browser tests |
| `frontend/src/` | React dashboard |

## Assumptions and limits

- The product note does not give rule weights, rule limits or score bands. The values in `rules.json` are ours.
- All data is made up, and the scenarios were written with these rules in mind. Results here say nothing about real-world accuracy.
- A payment is scored on the sender's account. A cash deposit is scored on the receiving account.
- Allow and Alert let the money move. Step-up, Hold and Block stop it. The step-up check itself is not built.
- Data is kept in memory, so restarting the server clears it.
- There is no login. Run it on your own machine only.
- Rules do not carry regulatory citations yet. These need to be checked against the source before they are added.
- Graph, machine learning, AI case summaries, maker-checker and the audit log are planned for Phase 2.
