from datetime import date

import duckdb

from taxi_data_agent.agent import build_agent
from taxi_data_agent.llm import PlannerUnavailable
from taxi_data_agent.planner import Plan


def candidate(sql):
    return Plan(route="sql", start=date(2025, 1, 1), end=date(2025, 12, 31), sql=sql)


def test_invalid_sql_is_repaired_once_with_dates_preserved(cfg):
    calls = []

    def initial(*args):
        return candidate(
            "SELECT * FROM fact_daily WHERE total_amount=(SELECT max(total_amount) FROM fact_daily)"
        )

    def repair(*args, repair_context):
        calls.append(repair_context)
        return candidate(
            "SELECT pickup_date,total_amount FROM fact_daily ORDER BY total_amount DESC LIMIT 1"
        )

    result = build_agent(cfg, mode="llm", planner=initial, repairer=repair).invoke(
        {"question": "Highest revenue on 2025-01-01"}, config={"recursion_limit": 8}
    )
    assert result["status"] == "ok"
    assert result["repair_attempts"] == 1 and len(calls) == 1
    assert "Subqueries" in calls[0]["validation_error"]
    assert result["plan"]["start"] == result["plan"]["end"] == date(2025, 1, 1)
    assert result["result"]["evidence"]["rows"][0]["total_amount"] == 100


def test_repair_cannot_bypass_safety_or_loop(cfg):
    calls = []

    def initial(*args):
        return candidate("SELECT * FROM read_csv('/tmp/secret')")

    def repair(*args, **kwargs):
        calls.append(True)
        return candidate("DELETE FROM fact_daily")

    result = build_agent(cfg, mode="llm", planner=initial, repairer=repair).invoke(
        {"question": "Total revenue on 2025-01-01"}, config={"recursion_limit": 8}
    )
    assert result["status"] == "rejected" and len(calls) == 1
    with duckdb.connect(str(cfg.database), read_only=True) as con:
        assert con.execute("SELECT count(*) FROM fact_daily").fetchone()[0] == 1


def test_repair_service_failure_is_explicit(cfg):
    def repair(*args, **kwargs):
        raise PlannerUnavailable("test outage")

    result = build_agent(
        cfg,
        mode="llm",
        planner=lambda *args: candidate("SELECT * FROM secret_table"),
        repairer=repair,
    ).invoke({"question": "Total revenue on 2025-01-01"})
    assert result["status"] == "unavailable"
    assert result["repair_attempts"] == 1


def test_explicit_sql_and_known_tools_do_not_call_model(cfg):
    def never(*args, **kwargs):
        raise AssertionError("A deterministic tool request must not call the model")

    graph = build_agent(cfg, mode="llm", planner=never, repairer=never)
    assert (
        graph.invoke({"question": "What timezone does pickup_date use?"})["plan"]["route"]
        == "dictionary"
    )
    assert graph.invoke({"question": "Plot revenue for 2027"})["status"] == "no_data"
    assert graph.invoke({"question": "Total revenue for 2040"})["status"] == "no_data"
    assert (
        graph.invoke({"question": "Daily revenue table for 2025-01-01"})["plan"]["route"] == "sql"
    )
    result = graph.invoke({"question": "SQL: DELETE FROM fact_daily"})
    assert result["status"] == "rejected" and result["repair_attempts"] == 0
