"""Calendar-aligned, causal features. Today's amount is only a label source."""

from datetime import date

from pyspark.sql import Window
from pyspark.sql import functions as F

FEATURES = [
    "previous_day_amount",
    "amount_lag_2",
    "amount_lag_7",
    "previous_day_trend",
    "previous_week_trend",
    "mean_amount_7d",
    "day_of_week",
    "month",
]


def daily_features(daily, start: date, end: date):
    spark = daily.sparkSession
    calendar = spark.range((end - start).days + 1).select(
        F.date_add(F.lit(start), F.col("id").cast("int")).alias("pickup_date")
    )
    result = calendar.join(daily, "pickup_date", "left")
    result = result.withColumn("has_observations", F.col("total_amount").isNotNull())
    window = Window.orderBy("pickup_date")
    result = result.withColumn("previous_day_amount", F.lag("total_amount").over(window))
    result = result.withColumn(
        "amount_trend",
        F.when(
            F.col("total_amount").isNotNull() & F.col("previous_day_amount").isNotNull(),
            F.when(F.col("total_amount") > F.col("previous_day_amount"), "Increasing").otherwise(
                "Decreasing"
            ),
        ),
    )
    result = (
        result.withColumn("amount_lag_2", F.lag("total_amount", 2).over(window))
        .withColumn("amount_lag_7", F.lag("total_amount", 7).over(window))
        .withColumn("previous_day_trend", F.lag("amount_trend").over(window))
        .withColumn("previous_week_trend", F.lag("amount_trend", 7).over(window))
    )
    past7 = window.rowsBetween(-7, -1)
    past28 = window.rowsBetween(-28, -1)
    result = (
        result.withColumn("history_days_7d", F.count("total_amount").over(past7))
        .withColumn(
            "mean_amount_7d",
            F.when(F.col("history_days_7d") == 7, F.avg("total_amount").over(past7)),
        )
        .withColumn("day_of_week", F.dayofweek("pickup_date"))
        .withColumn("month", F.month("pickup_date"))
        .withColumn("history_days_28d", F.count("total_amount").over(past28))
        .withColumn(
            "mean_amount_28d",
            F.when(F.col("history_days_28d") == 28, F.avg("total_amount").over(past28)),
        )
        .withColumn(
            "std_amount_28d",
            F.when(F.col("history_days_28d") == 28, F.stddev_samp("total_amount").over(past28)),
        )
    )
    result = result.withColumn(
        "anomaly_score",
        F.when(
            (F.col("std_amount_28d") > 0) & F.col("has_observations"),
            (F.col("total_amount") - F.col("mean_amount_28d")) / F.col("std_amount_28d"),
        ),
    )
    result = result.withColumn(
        "is_anomaly", F.when(F.col("anomaly_score").isNotNull(), F.abs("anomaly_score") > 3.0)
    )
    return result
