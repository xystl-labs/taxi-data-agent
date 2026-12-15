import json
from datetime import date

import httpx
import pytest

from taxi_data_agent.llm import PlannerUnavailable, llm_plan


def test_provider_plan_contract(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-key")
    monkeypatch.setenv("OPENAI_MODEL", "fixture-model")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://provider.invalid/v1")

    def handler(request):
        body = json.loads(request.content)
        assert body["response_format"]["json_schema"]["strict"]
        assert "fixture-key" not in request.content.decode()
        assert len(body["messages"]) == 2
        plan = {"route": "trend", "start": "2025-01-01", "end": "2025-01-31", "sql": None}
        return httpx.Response(
            200,
            json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(plan)}}]},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        plan = llm_plan(
            "January 2025 revenue trend", date(2025, 1, 1), date(2026, 5, 31), client=client
        )
    assert plan.route == "trend"


def test_bad_provider_result_is_not_executed(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-key")
    monkeypatch.setenv("OPENAI_MODEL", "fixture-model")
    with httpx.Client(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"choices": []}))
    ) as client:
        with pytest.raises(PlannerUnavailable):
            llm_plan("revenue", date(2025, 1, 1), date(2026, 5, 31), client=client)


def test_missing_configuration(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(PlannerUnavailable, match="Configure"):
        llm_plan("revenue", date(2025, 1, 1), date(2026, 5, 31))


def test_repair_context_is_sent_without_results_or_credentials(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-key")
    monkeypatch.setenv("OPENAI_MODEL", "fixture-model")

    def handler(request):
        body = json.loads(request.content)
        assert len(body["messages"]) == 3
        text = body["messages"][-1]["content"]
        assert "Subqueries" in text and "fixture-key" not in text
        plan = {
            "route": "sql",
            "start": "2025-01-01",
            "end": "2025-01-31",
            "sql": "SELECT sum(total_amount) FROM fact_daily",
        }
        return httpx.Response(
            200,
            json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(plan)}}]},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        plan = llm_plan(
            "revenue",
            date(2025, 1, 1),
            date(2025, 1, 31),
            client=client,
            repair_context={
                "previous_sql": "SELECT 1",
                "validation_error": "Subqueries not permitted",
            },
        )
    assert plan.route == "sql"
