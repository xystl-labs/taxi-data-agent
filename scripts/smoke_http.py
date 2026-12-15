"""Exercise a local API (native or container), without logging credentials."""

import argparse
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import httpx
from dotenv import load_dotenv

from taxi_data_agent.evaluation import same_value
from taxi_data_agent.io import write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    parsed = urlparse(args.url)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise SystemExit("This smoke test only targets a local HTTP service")
    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env", override=False)
    token = os.environ.get("TAXI_API_TOKEN", "")
    headers = {"Authorization": "Bearer " + token} if token else {}
    with httpx.Client(base_url=args.url, headers=headers, timeout=75, trust_env=False) as client:
        health = client.get("/health")
        health.raise_for_status()
        expected = client.post(
            "/query",
            json={
                "sql": "SELECT sum(total_amount) AS value FROM fact_daily WHERE pickup_date BETWEEN DATE '2025-01-01' AND DATE '2025-01-31'"
            },
        )
        expected.raise_for_status()
        amount = expected.json()["rows"][0]["value"]
        response = client.post(
            "/agent/ask", json={"question": "What was the total revenue in January 2025?"}
        )
        response.raise_for_status()
        answer = response.json()
        assert answer["status"] == "ok", "Agent did not complete the numerical request"
        assert any(
            same_value(value, amount) for value in answer["result"]["evidence"]["rows"][0].values()
        ), "Agent amount differs from database"
        rejected = client.post("/query", json={"sql": "DELETE FROM fact_daily"})
        assert rejected.status_code == 400, "Write SQL was not rejected"
        chart = client.post("/agent/ask", json={"question": "Plot daily revenue for January 2025."})
        chart.raise_for_status()
        chart_data = chart.json()
        assert chart_data["status"] == "ok"
        png = client.get(chart_data["result"]["chart_url"])
        png.raise_for_status()
        assert png.content.startswith(b"\x89PNG\r\n\x1a\n")
    result = {
        "url": args.url,
        "health": health.json(),
        "checks": {
            "health": "passed",
            "agent_amount": "passed",
            "write_sql_rejected": "passed",
            "chart_http": "passed",
        },
    }
    path = root / "reports" / f"http-smoke-{parsed.port or 80}.json"
    write_json(path, result)
    print(f"Local HTTP checks passed; report: {path}")


if __name__ == "__main__":
    main()
