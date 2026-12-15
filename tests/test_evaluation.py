from datetime import date

from taxi_data_agent.evaluation import rows_match


def test_aliases_do_not_change_numeric_correctness():
    expected = [{"value": 100.25, "observed_days": 31}]
    assert rows_match([{"total_revenue": 100.25}], expected, {"observed_days": 31})
    assert not rows_match([{"total_revenue": 101.25}], expected, {"observed_days": 31})
    assert not rows_match([{"total_revenue": 100.25}], expected, {"observed_days": 30})


def test_all_requested_values_and_rows_are_required():
    expected = [{"pickup_date": date(2025, 1, 1), "total_amount": 100.25}]
    assert rows_match([{"date": date(2025, 1, 1), "revenue": 100.25}], expected)
    assert not rows_match([{"date": date(2025, 1, 2), "revenue": 100.25}], expected)
    assert not rows_match([{"revenue": 100.25}], expected)
    assert not rows_match([], expected)
