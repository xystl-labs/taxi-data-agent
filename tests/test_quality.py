from datetime import datetime

from taxi_data_agent.config import load_config
from taxi_data_agent.etl import classify_trips


def test_quality_flags_retain_negative_and_reject_invalid(spark):
    start, end = datetime(2025, 1, 1, 1), datetime(2025, 1, 1, 2)
    rows = [
        (start, end, -10.0),
        (start, end, float("nan")),
        (start, end, float("inf")),
        (end, start, 10.0),
        (None, end, 10.0),
        (start, end, 5000.0),
    ]
    df = spark.createDataFrame(
        rows, "pickup_at timestamp_ntz, dropoff_at timestamp_ntz, amount_raw double"
    )
    result = classify_trips(df, load_config()).collect()
    assert [r.is_valid for r in result] == [True, False, False, False, False, True]
    assert result[0].negative_amount
    assert result[-1].high_amount
