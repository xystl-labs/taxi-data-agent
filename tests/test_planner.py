from datetime import date

from taxi_data_agent.planner import question_dates, rule_plan


def test_iso_named_dates_and_year():
    defaults = (date(2025, 1, 1), date(2026, 5, 31))
    assert question_dates("Anomalies on 2025-01-01", *defaults) == (
        date(2025, 1, 1),
        date(2025, 1, 1),
    )
    assert question_dates("Plot revenue for 2027", *defaults) == (
        date(2027, 1, 1),
        date(2027, 12, 31),
    )
    assert question_dates("Revenue on January 2, 2025", *defaults) == (
        date(2025, 1, 2),
        date(2025, 1, 2),
    )


def test_daily_average_is_an_aggregate():
    plan = rule_plan("Average daily revenue for February 2025", date(2025, 1, 1), date(2026, 5, 31))
    assert "avg(total_amount)" in plan.sql


def test_english_month_ranges_and_numeric_questions():
    defaults = (date(2025, 1, 1), date(2026, 5, 31))
    assert question_dates("Revenue in January 2025", *defaults) == (
        date(2025, 1, 1),
        date(2025, 1, 31),
    )
    assert question_dates("Revenue from Dec 2024 to Feb 2025", *defaults) == (
        date(2024, 12, 1),
        date(2025, 2, 28),
    )
    assert rule_plan("What is the total revenue for 2027?", *defaults).route == "sql"
