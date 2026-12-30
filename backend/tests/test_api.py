import pytest
from fastapi.testclient import TestClient

from api import create_app


@pytest.fixture
def client():
    return TestClient(create_app(seed=1))


def test_scenario_appears_in_feed_and_cases(client):
    made = client.post("/api/scenarios/Scam call")
    assert made.status_code == 201
    body = made.json()
    assert (body["score"], body["action"], body["customer"]) == (850, "Block + Case", "Asha Verma")
    assert client.get("/api/events").json()[0]["id"] == body["id"]
    assert [c["id"] for c in client.get("/api/cases").json()] == [body["id"]]


def test_same_scenario_gives_same_score_every_time(client):
    for name, score in (("Scam call", 850), ("Mule ring", 1000), ("Structuring", 320), ("Account takeover", 550), ("High-risk payee", 750), ("Normal payment", 0)):
        assert {client.post(f"/api/scenarios/{name}").json()["score"] for _ in range(4)} == {score}


def test_allowed_event_has_no_case(client):
    assert client.post("/api/scenarios/Normal payment").json()["case_id"] is None
    assert client.get("/api/cases").json() == []


def test_unknown_scenario(client):
    assert client.post("/api/scenarios/Nope").status_code == 404


def test_simulator_runs_and_most_events_are_allowed(client):
    actions = [client.post("/api/simulate").json()["action"] for _ in range(300)]
    assert actions.count("Allow") / 300 > 0.8
    assert "Block + Case" in actions


def test_events_limit(client):
    for _ in range(5):
        client.post("/api/simulate")
    assert len(client.get("/api/events?limit=3").json()) == 3
    assert client.get("/api/events?limit=0").status_code == 422
    assert client.get("/api/events?limit=201").status_code == 422


def test_send_own_event(client):
    reply = client.post("/api/events", json={
        "type": "payment", "account_id": "ACC-P0", "payee_account": "ACC-NEW", "amount": 500,
        "device": {"id": "DEV-P0", "rooted": True},
    })
    assert reply.status_code == 201
    assert {r["id"] for r in reply.json()["reasons"]} == {"DEV-03", "FRM-01"}
    # Numbers too big for the database are refused, not a server error.
    huge = {"type": "payment", "account_id": "ACC-P0", "payee_account": "X", "amount": 10**30}
    assert client.post("/api/events", json=huge).status_code == 422
    for payee in ("", "ACC-P0"):  # no payee, or paying yourself
        assert client.post("/api/events", json={**huge, "amount": 5, "payee_account": payee}).status_code == 422


@pytest.mark.parametrize("body,status", [
    ({"type": "payment", "account_id": "ACC-NOBODY", "payee_account": "X", "amount": 5}, 404),
    ({"type": "payment", "account_id": "ACC-P0", "payee_account": "X"}, 422),
    ({"type": "payment", "account_id": "ACC-P0", "amount": 5}, 422),
    ({"type": "payment", "account_id": "ACC-P0", "payee_account": "X", "amount": 0}, 422),
    ({"type": "payment", "account_id": "ACC-P0", "payee_account": "X", "amount": -5}, 422),
    ({"type": "deposit", "account_id": "ACC-P0"}, 422),
    ({"type": "session", "account_id": "ACC-P0"}, 422),
    ({"type": "onboarding", "account_id": "ACC-P0"}, 422),
    ({"type": "refund", "account_id": "ACC-P0"}, 422),
])
def test_bad_events_are_rejected(client, body, status):
    assert client.post("/api/events", json=body).status_code == status
    assert client.get("/api/events").json() == []


def test_close_case_once_only(client):
    case_id = client.post("/api/scenarios/Structuring").json()["case_id"]
    url = f"/api/cases/{case_id}/disposition"
    assert client.post(url, json={"disposition": "MAYBE"}).status_code == 422
    closed = client.post(url, json={"disposition": "FRAUD"}).json()
    assert (closed["case_status"], closed["disposition"]) == ("CLOSED", "FRAUD")
    assert client.post(url, json={"disposition": "GENUINE"}).status_code == 409
    assert client.post(f"/api/cases/{10**30}/disposition", json={"disposition": "FRAUD"}).status_code == 422
    assert client.post("/api/cases/999/disposition", json={"disposition": "FRAUD"}).status_code == 404


def test_reset_clears_everything(client):
    client.post("/api/scenarios/Scam call")
    assert client.post("/api/reset").status_code == 204
    assert client.get("/api/events").json() == client.get("/api/cases").json() == []
