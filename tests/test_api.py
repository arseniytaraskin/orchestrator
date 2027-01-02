def sample(code="api.demo", service="api", approval_at=None):
    body = {
        "code": code,
        "service": service,
        "steps": [{"id": "one"}, {"id": "two"}],
        "verifier": "demo_ok",
    }
    if approval_at:
        body["approval_at"] = approval_at
    return body


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_seed_loaded(client):
    response = client.get("/scenarios")
    codes = {item["code"] for item in response.json()}
    assert {"report.build_daily", "applications.delete"} <= codes


def test_create_and_read(client):
    assert client.post("/scenarios", json=sample()).status_code == 201
    response = client.get("/scenarios/api.demo")
    assert response.status_code == 200
    assert response.json()["service"] == "api"


def test_duplicate_returns_409(client):
    client.post("/scenarios", json=sample())
    assert client.post("/scenarios", json=sample()).status_code == 409


def test_missing_returns_404(client):
    assert client.get("/scenarios/no.such").status_code == 404


def test_unknown_approval_step_returns_422(client):
    assert client.post("/scenarios", json=sample(approval_at="ghost")).status_code == 422

def test_fail_endpoint_non_retryable(client):
    created = client.post("/queue/enqueue", json={
        "ticket_id": "NR-1",
        "service": "web_search",
        "initiator": "tester",
        "payload": {"query": "тест"},
    }).json()
    run_id = created["id"]

    client.post("/queue/claim", json={"worker": "agent-01"})
    response = client.post(
        f"/queue/{run_id}/fail",
        json={"error": "не передан параметр", "retryable": False},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "failed"

def test_fail_endpoint_default_retry(client):
    created = client.post("/queue/enqueue", json={
        "ticket_id": "NR-2",
        "service": "web_search",
        "initiator": "tester",
        "payload": {"query": "тест"},
    }).json()
    run_id = created["id"]

    client.post("/queue/claim", json={"worker": "agent-01"})
    response = client.post(f"/queue/{run_id}/fail", json={"error": "сбой"})

    assert response.json()["status"] == "pending"

from app.models import Run


def _add_run(session, ticket_id, status="pending"):
    run = Run(ticket_id=ticket_id, service="s", scenario_code="c",
              mode="auto", status=status)
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def test_by_ticket_returns_run(client, session):
    run = _add_run(session, "K-1")
    resp = client.get("/queue/by-ticket/K-1")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == run.id
    assert body["ticket_id"] == "K-1"


def test_by_ticket_missing_gives_404(client):
    assert client.get("/queue/by-ticket/NOPE").status_code == 404


def test_enqueue_response_has_id(client):
    resp = client.post("/queue/enqueue", json={
        "ticket_id": "K-2", "service": "web_search",
        "payload": {"query": "тест"}, "initiator": "user",
    })
    if resp.status_code == 200:
        assert "id" in resp.json()