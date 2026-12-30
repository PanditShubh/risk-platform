"""REST API over the risk engine. Run: uvicorn api:app --port 8000

Every endpoint is `async def` with no `await` inside, so requests run one at a
time and never touch the database together.
"""
import json
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Path as PathParam, Query
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from engine import CONFIG, process
from scenarios import SCENARIOS, iso
from simulator import Simulator

MAX_RUPEES = 1_000_000_000_000  # keeps numbers small enough for the database
MAX_CASE_ID = 1_000_000_000
FRONTEND = Path(__file__).parents[1] / "frontend" / "dist"

DECISION_SQL = """
    SELECT d.id, d.event_type, d.account_id, d.payee_account, d.amount, d.score, d.action,
           d.reasons, d.standalone, d.ts, cu.name AS customer,
           ca.id AS case_id, ca.status AS case_status, ca.disposition
    FROM decisions d
    JOIN customers cu ON cu.id = d.customer_id
    LEFT JOIN cases ca ON ca.decision_id = d.id
"""


class Device(BaseModel):
    id: str = Field(min_length=1)
    remote_access: bool = False
    screen_share: bool = False
    on_call: bool = False
    rooted: bool = False


class EventIn(BaseModel):
    type: Literal["onboarding", "session", "payment", "deposit"]
    account_id: str
    amount: Optional[int] = Field(default=None, gt=0, le=MAX_RUPEES)
    payee_account: Optional[str] = Field(default=None, min_length=1)
    expected_monthly_turnover: Optional[int] = Field(default=None, ge=0, le=MAX_RUPEES)
    device: Optional[Device] = None

    @model_validator(mode="after")
    def needed_fields(self):
        needed = {
            "payment": ["amount", "payee_account"],
            "deposit": ["amount"],
            "onboarding": ["expected_monthly_turnover"],
            "session": ["device"],
        }[self.type]
        missing = [name for name in needed if getattr(self, name) is None]
        if missing:
            raise ValueError(f"{self.type} needs: {', '.join(missing)}")
        if self.payee_account == self.account_id:
            raise ValueError("An account cannot pay itself")
        return self


class DispositionIn(BaseModel):
    disposition: Literal["FRAUD", "GENUINE"]


def create_app(seed=None):
    app = FastAPI(title="Integrated Risk Platform")
    app.state.sim = Simulator(seed)

    def read(where="", args=()):
        cursor = app.state.sim.db.execute(DECISION_SQL + where, args)
        names = [column[0] for column in cursor.description]
        rows = [dict(zip(names, row)) for row in cursor.fetchall()]
        for row in rows:
            row["reasons"] = json.loads(row["reasons"])
            row["standalone"] = json.loads(row["standalone"])
        return rows

    def read_one(decision_id):
        return read("WHERE d.id = ?", (decision_id,))[0]

    @app.get("/api/config")
    async def config():
        return {"bands": CONFIG["bands"], "scenarios": list(SCENARIOS)}

    @app.get("/api/events")
    async def events(limit: int = Query(50, ge=1, le=200)):
        return read("ORDER BY d.id DESC LIMIT ?", (limit,))

    @app.post("/api/events", status_code=201)
    async def add_event(body: EventIn):
        sim = app.state.sim
        owner = sim.db.execute(
            "SELECT customer_id FROM accounts WHERE id = ?", (body.account_id,)
        ).fetchone()
        if owner is None:
            raise HTTPException(404, "Account not found")
        event = body.model_dump(exclude_none=True)
        event.update(customer_id=owner[0], ts=iso(sim.tick()))
        return read_one(process(sim.db, event)["id"])

    @app.post("/api/simulate", status_code=201)
    async def simulate():
        return read_one(app.state.sim.next()["id"])

    @app.post("/api/scenarios/{name}", status_code=201)
    async def run_scenario(name: str):
        if name not in SCENARIOS:
            raise HTTPException(404, "Scenario not found")
        return read_one(app.state.sim.run_scenario(name)["id"])

    @app.get("/api/cases")
    async def cases():
        return read("WHERE ca.id IS NOT NULL ORDER BY ca.status DESC, d.score DESC, d.id DESC")

    @app.post("/api/cases/{case_id}/disposition")
    async def close_case(body: DispositionIn, case_id: int = PathParam(ge=1, le=MAX_CASE_ID)):
        db = app.state.sim.db
        case = db.execute("SELECT status, decision_id FROM cases WHERE id = ?", (case_id,)).fetchone()
        if case is None:
            raise HTTPException(404, "Case not found")
        if case[0] != "OPEN":
            raise HTTPException(409, "Case is already closed")
        db.execute(
            "UPDATE cases SET status = 'CLOSED', disposition = ? WHERE id = ?",
            (body.disposition, case_id),
        )
        db.commit()
        return read_one(case[1])

    @app.post("/api/reset", status_code=204)
    async def reset():
        app.state.sim = Simulator(seed)

    # After `npm run build`, this one server also serves the dashboard.
    if FRONTEND.exists():
        app.mount("/", StaticFiles(directory=FRONTEND, html=True))
    return app


app = create_app()
