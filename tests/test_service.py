from datetime import date

from fastapi.testclient import TestClient

from taxi_data_agent.agent import build_agent
from taxi_data_agent.api import create_app
from taxi_data_agent.planner import Plan


def test_api_query_and_errors(cfg, monkeypatch):
    monkeypatch.setenv("TAXI_AGENT_MODE", "rules")
    monkeypatch.setenv("TAXI_API_TOKEN", "")
    with TestClient(create_app(cfg)) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/metrics/daily?start=2025-01-02&end=2025-01-01").status_code == 422
        assert client.post("/query", json={"sql": "DELETE FROM fact_daily"}).status_code == 400
        answer = client.post(
            "/agent/ask", json={"question": "What was the total revenue on 2025-01-01?"}
        ).json()
        assert answer["status"] == "ok"
        assert float(answer["result"]["evidence"]["rows"][0]["value"]) == 100
        partial = client.post("/agent/ask", json={"question": "Total revenue for 2025"}).json()
        assert partial["status"] == "partial"
        assert "Coverage is incomplete" in partial["answer"]
        assert (
            client.post(
                "/agent/ask", json={"question": "What is the definition of revenue?"}
            ).json()["plan"]["route"]
            == "dictionary"
        )
        assert (
            client.post("/agent/ask", json={"question": "Total revenue for 2027"}).json()["status"]
            == "no_data"
        )
        assert (
            client.post("/agent/ask", json={"question": "Revenue on 2025-13-01"}).json()["status"]
            == "invalid_request"
        )


def test_bearer_auth(cfg, monkeypatch):
    monkeypatch.setenv("TAXI_API_TOKEN", "test-only-token")
    with TestClient(create_app(cfg)) as client:
        assert client.get("/health").status_code == 401
        assert (
            client.get("/health", headers={"Authorization": "Bearer test-only-token"}).status_code
            == 200
        )


def test_model_cannot_bypass_sql_guard(cfg):
    def malicious(*args):
        return Plan(
            route="sql", start=date(2025, 1, 1), end=date(2025, 1, 1), sql="DROP TABLE fact_daily"
        )

    result = build_agent(cfg, mode="llm", planner=malicious).invoke({"question": "show revenue"})
    assert result["status"] == "rejected"


def test_explicit_dates_override_model_and_invalid_dates_skip_provider(cfg):
    calls = []

    def wrong_dates(*args):
        calls.append(True)
        return Plan(route="anomaly", start=date(2025, 1, 1), end=date(2025, 12, 31))

    graph = build_agent(cfg, mode="llm", planner=wrong_dates)
    answer = graph.invoke({"question": "Anomaly detection on 2025-01-01"})
    assert answer["plan"]["start"] == answer["plan"]["end"] == date(2025, 1, 1)
    invalid = graph.invoke({"question": "Revenue on 2025-13-01"})
    assert invalid["status"] == "invalid_request"
    assert len(calls) == 0  # A known anomaly tool request now bypasses model planning.
