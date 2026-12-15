"""Materialized analytics database; raw Parquet is never exposed to queries."""

import json
import uuid
from pathlib import Path

import duckdb

from .config import Config
from .definitions import DEFINITIONS
from .etl import latest_run


def build_warehouse(cfg: Config) -> dict:
    run = latest_run(cfg)
    gold = Path(run["gold"])
    predictions = gold / "predictions"
    if not predictions.exists():
        raise ValueError("Run training before building the warehouse")
    cfg.database.parent.mkdir(parents=True, exist_ok=True)
    temp = cfg.database.with_name(f"build-{uuid.uuid4().hex}.duckdb")
    try:
        with duckdb.connect(str(temp)) as con:
            con.execute(
                "CREATE TABLE fact_daily AS SELECT * FROM read_parquet(?)",
                [str(gold / "daily" / "*.parquet")],
            )
            con.execute("ALTER TABLE fact_daily ADD PRIMARY KEY (pickup_date)")
            con.execute("""CREATE TABLE dim_date AS SELECT pickup_date AS date,
                        year(pickup_date) AS year, month(pickup_date) AS month,
                        isodow(pickup_date) AS iso_weekday,
                        isodow(pickup_date) IN (6,7) AS is_weekend FROM fact_daily""")
            con.execute("ALTER TABLE dim_date ADD PRIMARY KEY (date)")
            con.execute(
                "CREATE TABLE fact_prediction AS SELECT * FROM read_parquet(?)",
                [str(predictions / "*.parquet")],
            )
            con.execute("ALTER TABLE fact_prediction ADD PRIMARY KEY (pickup_date, model)")
            con.execute(
                "CREATE TABLE metric_definitions (name VARCHAR PRIMARY KEY, title VARCHAR, unit VARCHAR, definition VARCHAR, aliases VARCHAR)"
            )
            con.executemany(
                "INSERT INTO metric_definitions VALUES (?, ?, ?, ?, ?)",
                [
                    [item[k] for k in ("name", "title", "unit", "definition", "aliases")]
                    for item in DEFINITIONS
                ],
            )
            con.execute("CREATE TABLE pipeline_run (run_id VARCHAR PRIMARY KEY, metadata JSON)")
            con.execute(
                "INSERT INTO pipeline_run VALUES (?, ?)",
                [
                    run["run_id"],
                    json.dumps(
                        {"gold_summary": run["gold_summary"], "quality_summary": run["summary"]}
                    ),
                ],
            )
            con.execute("CREATE TABLE model_metrics (model VARCHAR PRIMARY KEY, metrics JSON)")
            metrics = json.loads(
                (Path(run["report_dir"]) / "modeling" / "metrics.json").read_text()
            )
            con.executemany(
                "INSERT INTO model_metrics VALUES (?, ?)",
                [(name, json.dumps(value)) for name, value in metrics["test"].items()],
            )
            counts = {
                name: con.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
                for name in ("fact_daily", "dim_date", "fact_prediction")
            }
            con.execute("CHECKPOINT")
        if cfg.database.exists():
            cfg.database.replace(cfg.database.with_suffix(".duckdb.previous"))
        temp.replace(cfg.database)
    finally:
        temp.unlink(missing_ok=True)
    return {"database": str(cfg.database), "run_id": run["run_id"], "tables": counts}
