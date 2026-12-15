import duckdb
from fastapi.testclient import TestClient

from taxi_data_agent.api import create_app


def test_public_interface_keeps_data_and_charts_protected(cfg, monkeypatch):
    monkeypatch.setenv("TAXI_AGENT_MODE", "rules")
    monkeypatch.setenv("TAXI_API_TOKEN", "ui-test-token")
    with TestClient(create_app(cfg)) as client:
        page = client.get("/")
        assert page.status_code == 200 and '<html lang="en">' in page.text
        assert "ui-test-token" not in page.text
        assert client.get("/assets/app.js").status_code == 200
        assert client.get("/assets/app.css").status_code == 200
        for path in ["/health", "/metrics/overview", "/dictionary", "/charts/" + "a" * 32 + ".png"]:
            assert client.get(path).status_code == 401
        assert client.post("/agent/ask", json={"question": "Revenue in 2025"}).status_code == 401
        headers = {"Authorization": "Bearer ui-test-token"}
        assert client.get("/metrics/overview", headers=headers).status_code == 200
        response = client.post(
            "/agent/ask", headers=headers, json={"question": "Total revenue on January 1, 2025"}
        )
        assert response.json()["status"] == "ok"


def test_overview_distinguishes_missing_dates_from_observed_zero(cfg, monkeypatch):
    monkeypatch.setenv("TAXI_AGENT_MODE", "rules")
    monkeypatch.setenv("TAXI_API_TOKEN", "")
    with duckdb.connect(str(cfg.database)) as con:
        con.execute("""INSERT INTO fact_daily (pickup_date, total_amount, trip_count, is_anomaly)
                       VALUES (DATE '2025-01-02', NULL, NULL, NULL),
                              (DATE '2025-01-03', 0, 1, false)""")
    with TestClient(create_app(cfg)) as client:
        result = client.get("/metrics/overview?start=2025-01-01&end=2025-01-03").json()
        assert result["total_revenue"] == 100
        assert result["total_trips"] == 3
        assert result["observed_days"] == 2
        assert result["calendar_days"] == result["requested_days"] == 3
        assert client.get("/metrics/overview?start=2025-02-01&end=2025-01-01").status_code == 422
