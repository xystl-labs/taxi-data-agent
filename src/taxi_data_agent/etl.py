"""Raw → Silver → Gold, with immutable run directories and auditable checks."""

import json
import platform
import uuid
from dataclasses import asdict
from datetime import UTC, datetime

from pyspark.sql import functions as F

from .config import Config
from .features import daily_features
from .io import inspect_inputs, read_trips, write_json
from .runtime import create_spark


def classify_trips(trips, cfg: Config):
    frame = trips.withColumn("pickup_date", F.to_date("pickup_at"))
    amount = F.col("amount_raw")
    flags = {
        "missing_pickup": F.col("pickup_at").isNull(),
        "outside_date_range": F.col("pickup_date").isNotNull()
        & ~F.col("pickup_date").between(cfg.start_date, cfg.end_date),
        "invalid_amount": amount.isNull() | F.isnan(amount) | (F.abs(amount) == float("inf")),
        "missing_dropoff": F.col("dropoff_at").isNull(),
        "reversed_time": F.col("dropoff_at") < F.col("pickup_at"),
    }
    for name, condition in flags.items():
        frame = frame.withColumn(name, F.coalesce(condition, F.lit(False)))
    frame = frame.withColumn("total_amount", F.expr("try_cast(amount_raw as decimal(20,2))"))
    frame = frame.withColumn(
        "invalid_amount", F.col("invalid_amount") | F.col("total_amount").isNull()
    )
    invalid = F.lit(False)
    for name in flags:
        invalid = invalid | F.col(name)
    return (
        frame.withColumn("is_valid", ~invalid)
        .withColumn("negative_amount", F.coalesce(amount < 0, F.lit(False)))
        .withColumn(
            "high_amount", F.coalesce(F.abs(amount) > cfg.high_amount_threshold, F.lit(False))
        )
    )


def run_etl(cfg: Config) -> dict:
    manifest = inspect_inputs(cfg.raw_dir)
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    report_dir = cfg.reports_dir / run_id
    silver = cfg.processed_dir / "silver" / run_id
    gold = cfg.processed_dir / "gold" / run_id
    spark = create_spark(cfg)
    try:
        trips = read_trips(spark, cfg.raw_dir, manifest)
        classified = classify_trips(trips, cfg)
        checks = [
            "missing_pickup",
            "outside_date_range",
            "invalid_amount",
            "missing_dropoff",
            "reversed_time",
            "negative_amount",
            "high_amount",
            "is_valid",
        ]
        summary = (
            classified.agg(
                F.count("*").alias("raw_rows"),
                *[F.sum(F.col(name).cast("long")).alias(name) for name in checks],
            )
            .first()
            .asDict()
        )
        summary["rejected_rows"] = summary["raw_rows"] - summary["is_valid"]
        if summary["is_valid"] == 0:
            raise ValueError("No valid trips remain after quality checks")
        # Materialize Silver once. Rejected rows remain recoverable from immutable raw data.
        valid = classified.filter("is_valid").select(
            "pickup_at",
            "dropoff_at",
            "pickup_date",
            "total_amount",
            "source_file",
            "negative_amount",
            "high_amount",
        )
        (
            valid.withColumn("pickup_month", F.date_format("pickup_date", "yyyy-MM"))
            .write.mode("errorifexists")
            .partitionBy("pickup_month")
            .parquet(str(silver))
        )
        cleaned = spark.read.parquet(str(silver))
        daily = cleaned.groupBy("pickup_date").agg(
            F.sum("total_amount").alias("total_amount"),
            F.count("*").alias("trip_count"),
            F.sum(F.col("negative_amount").cast("long")).alias("negative_amount_count"),
            F.sum(F.col("high_amount").cast("long")).alias("high_amount_count"),
        )
        rejected_daily = (
            classified.filter(F.col("pickup_date").between(cfg.start_date, cfg.end_date))
            .groupBy("pickup_date")
            .agg(F.sum((~F.col("is_valid")).cast("long")).alias("rejected_trip_count"))
        )
        daily = daily.join(rejected_daily, "pickup_date", "left")
        features = daily_features(daily, cfg.start_date, cfg.end_date)
        features.coalesce(1).write.mode("errorifexists").parquet(str(gold / "daily"))
        # Separate raw-date-only aggregation for faithful coursework comparison.
        reference_daily = (
            trips.withColumn("pickup_date", F.to_date("pickup_at"))
            .filter(F.col("pickup_date").between(cfg.start_date, cfg.end_date))
            .groupBy("pickup_date")
            .agg(F.sum("amount_raw").alias("total_amount"))
        )
        daily_features(reference_daily, cfg.start_date, cfg.end_date).coalesce(1).write.mode(
            "errorifexists"
        ).parquet(str(gold / "assignment_reference"))
        quality = {
            "run_id": run_id,
            "config": asdict(cfg),
            "input_files": manifest,
            "summary": summary,
            "python": platform.python_version(),
            "spark": spark.version,
            "rules": {
                "negative_and_high_amounts": "flagged and retained when otherwise valid",
                "invalid_records": "excluded from Silver; rules may overlap",
                "currency": "decimal(20,2), Spark cast rounding",
                "missing_dates": "null amount; never zero filled",
                "completeness": "observed trips do not prove full-day source completeness",
            },
        }
        records = spark.read.parquet(str(gold / "daily"))
        quality["gold"] = (
            records.agg(
                F.count("*").alias("calendar_days"),
                F.sum((~F.col("has_observations")).cast("int")).alias("missing_days"),
                F.sum(F.col("is_anomaly").cast("int")).alias("anomaly_days"),
            )
            .first()
            .asDict()
        )
        write_json(report_dir / "quality.json", quality)
        result = {
            "run_id": run_id,
            "silver": str(silver),
            "gold": str(gold),
            "report_dir": str(report_dir),
            "summary": summary,
            "gold_summary": quality["gold"],
        }
        write_json(cfg.reports_dir / "latest.json", result)
        return result
    finally:
        spark.stop()


def latest_run(cfg: Config) -> dict:
    path = cfg.reports_dir / "latest.json"
    if not path.exists():
        raise ValueError("No completed ETL run. Run taxi-agent etl first.")
    return json.loads(path.read_text())
