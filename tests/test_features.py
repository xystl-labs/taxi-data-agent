from datetime import date, timedelta

from taxi_data_agent.features import FEATURES, daily_features


def make_daily(spark, missing=(), change_day=None):
    start = date(2025, 1, 1)
    return spark.createDataFrame(
        [
            (
                start + timedelta(days=i),
                float(10000 if change_day is not None and i >= change_day else i + 1),
            )
            for i in range(40)
            if i not in missing
        ],
        "pickup_date date, total_amount double",
    )


def test_missing_date_is_unknown_not_zero(spark):
    rows = daily_features(make_daily(spark, missing=(10,)), date(2025, 1, 1), date(2025, 2, 9))
    by_day = {r.pickup_date: r for r in rows.collect()}
    missing = by_day[date(2025, 1, 11)]
    tomorrow = by_day[date(2025, 1, 12)]
    assert missing.total_amount is None and missing.amount_trend is None
    assert tomorrow.previous_day_amount is None and tomorrow.amount_trend is None
    assert tomorrow.mean_amount_7d is None
    assert by_day[date(2025, 1, 18)].amount_lag_7 is None


def test_future_changes_cannot_change_historical_features(spark):
    args = (date(2025, 1, 1), date(2025, 2, 9))
    original = daily_features(make_daily(spark), *args).filter("pickup_date = '2025-02-05'").first()
    changed = (
        daily_features(make_daily(spark, change_day=35), *args)
        .filter("pickup_date = '2025-02-05'")
        .first()
    )
    assert [original[x] for x in FEATURES] == [changed[x] for x in FEATURES]
    assert original.history_days_28d == 28 and original.mean_amount_28d is not None
    assert original.mean_amount_28d == changed.mean_amount_28d


def test_flat_day_is_decreasing_and_warmup_is_null(spark):
    df = spark.createDataFrame(
        [(date(2025, 1, 1), 10.0), (date(2025, 1, 2), 10.0)],
        "pickup_date date, total_amount double",
    )
    rows = daily_features(df, date(2025, 1, 1), date(2025, 1, 2)).orderBy("pickup_date").collect()
    assert rows[0].amount_trend is None
    assert rows[1].amount_trend == "Decreasing"
    assert rows[1].mean_amount_7d is None
