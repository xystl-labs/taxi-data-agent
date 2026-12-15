"""Chronological baseline comparison; final test data never selects parameters."""

from pathlib import Path

from pyspark.ml import Pipeline
from pyspark.ml.classification import DecisionTreeClassifier
from pyspark.ml.feature import OneHotEncoder, StringIndexer, StringIndexerModel, VectorAssembler
from pyspark.sql import functions as F

from .config import Config
from .etl import latest_run
from .features import FEATURES
from .io import write_json
from .runtime import create_spark

NUMERIC = ["previous_day_amount", "amount_lag_2", "amount_lag_7", "mean_amount_7d"]
CATEGORICAL = ["previous_day_trend", "previous_week_trend", "day_of_week", "month"]


def classification_metrics(pairs: list[tuple[int, int]]) -> dict:
    if not pairs:
        raise ValueError("No evaluation samples")
    matrix = [[0, 0], [0, 0]]
    for truth, prediction in pairs:
        if truth not in (0, 1) or prediction not in (0, 1):
            raise ValueError("Binary labels must be 0 or 1")
        matrix[truth][prediction] += 1
    per_class = {}
    for i, name in enumerate(["Decreasing", "Increasing"]):
        tp = matrix[i][i]
        predicted = sum(row[i] for row in matrix)
        support = sum(matrix[i])
        precision = tp / predicted if predicted else 0.0
        recall = tp / support if support else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[name] = {"precision": precision, "recall": recall, "f1": f1, "support": support}
    return {
        "n": len(pairs),
        "accuracy": (matrix[0][0] + matrix[1][1]) / len(pairs),
        "macro_precision": sum(x["precision"] for x in per_class.values()) / 2,
        "macro_recall": sum(x["recall"] for x in per_class.values()) / 2,
        "macro_f1": sum(x["f1"] for x in per_class.values()) / 2,
        "confusion_matrix": matrix,
        "label_order": ["Decreasing", "Increasing"],
        "per_class": per_class,
    }


def pipeline(depth: int) -> Pipeline:
    indexed = [name + "_index" for name in CATEGORICAL]
    encoded = [name + "_encoded" for name in CATEGORICAL]
    return Pipeline(
        stages=[
            StringIndexerModel.from_labels(
                ["Decreasing", "Increasing"], inputCol="amount_trend", outputCol="label"
            ),
            StringIndexer(inputCols=CATEGORICAL, outputCols=indexed, handleInvalid="keep"),
            OneHotEncoder(inputCols=indexed, outputCols=encoded),
            VectorAssembler(inputCols=NUMERIC + encoded, outputCol="features"),
            DecisionTreeClassifier(maxDepth=depth, maxBins=16, seed=42),
        ]
    )


def evaluate(frame) -> dict:
    return classification_metrics(
        [(int(r.label), int(r.prediction)) for r in frame.select("label", "prediction").collect()]
    )


def labeled(frame):
    return frame.withColumn(
        "label", F.when(F.col("amount_trend") == "Increasing", 1.0).otherwise(0.0)
    )


def run_training(cfg: Config) -> dict:
    run = latest_run(cfg)
    output = Path(run["report_dir"]) / "modeling"
    if output.exists():
        raise ValueError("Models already exist for this ETL run; use a new ETL run for retraining")
    spark = create_spark(cfg)
    try:
        daily = spark.read.parquet(str(Path(run["gold"]) / "daily"))
        eligible = daily.dropna(subset=FEATURES + ["amount_trend"])
        training = eligible.filter(F.col("pickup_date") <= cfg.train_end).cache()
        testing = eligible.filter(F.col("pickup_date") > cfg.train_end).cache()
        fit = training.filter(F.col("pickup_date") < cfg.validation_start)
        validation = training.filter(F.col("pickup_date") >= cfg.validation_start)
        counts = {
            "train": training.count(),
            "test": testing.count(),
            "tuning_train": fit.count(),
            "validation": validation.count(),
        }
        if min(counts.values()) == 0:
            raise ValueError(f"Empty temporal split: {counts}")
        validation_scores = []
        for depth in [3, 5, 7]:
            fitted = pipeline(depth).fit(fit)
            validation_scores.append({"max_depth": depth, **evaluate(fitted.transform(validation))})
        best = max(validation_scores, key=lambda row: (row["macro_f1"], -row["max_depth"]))
        model = pipeline(best["max_depth"]).fit(training)
        model.write().save(str(output / "decision_tree"))
        fixed_baseline = pipeline(5).fit(training)
        fixed_baseline.write().save(str(output / "decision_tree_baseline"))
        train_metrics = evaluate(model.transform(training))
        majority = (
            training.groupBy("amount_trend")
            .count()
            .orderBy(F.desc("count"), "amount_trend")
            .first()
            .amount_trend
        )
        predictions = {
            "decision_tree": model.transform(testing),
            "decision_tree_baseline": fixed_baseline.transform(testing),
            "majority": labeled(testing).withColumn(
                "prediction", F.lit(float(majority == "Increasing"))
            ),
            "previous_day": labeled(testing).withColumn(
                "prediction",
                F.when(F.col("previous_day_trend") == "Increasing", 1.0).otherwise(0.0),
            ),
            "previous_week": labeled(testing).withColumn(
                "prediction",
                F.when(F.col("previous_week_trend") == "Increasing", 1.0).otherwise(0.0),
            ),
        }
        scores, prediction_tables = {}, []
        for name, frame in predictions.items():
            scores[name] = evaluate(frame)
            prediction_tables.append(
                frame.select("pickup_date", "label", "prediction")
                .withColumn("model", F.lit(name))
                .withColumn("split", F.lit("test"))
            )
        all_predictions = prediction_tables[0]
        for frame in prediction_tables[1:]:
            all_predictions = all_predictions.unionByName(frame)
        all_predictions.coalesce(1).write.parquet(str(Path(run["gold"]) / "predictions"))
        # Original task reproduction kept separate from cleaned-data results.
        reference = spark.read.parquet(str(Path(run["gold"]) / "assignment_reference")).dropna(
            subset=FEATURES + ["amount_trend"]
        )
        reference_train = reference.filter(F.col("pickup_date") <= cfg.train_end)
        reference_test = reference.filter(F.col("pickup_date") > cfg.train_end)
        reference_model = pipeline(5).fit(reference_train)
        reference_metrics = evaluate(reference_model.transform(reference_test))
        result = {
            "run_id": run["run_id"],
            "counts": counts,
            "feature_columns": FEATURES,
            "label_mapping": {"Decreasing": 0, "Increasing": 1},
            "split": {
                "train_end": cfg.train_end,
                "validation_start": cfg.validation_start,
                "test_end": cfg.end_date,
            },
            "protocol": "Rolling one-day prediction with previous observed actuals; NOT a 151-day open-loop forecast",
            "parameter_selection": "macro F1 on the final 2025 validation period only; tie prefers shallow tree",
            "validation_scores": validation_scores,
            "selected_depth": best["max_depth"],
            "fixed_baseline_depth": 5,
            "train_decision_tree": train_metrics,
            "test": scores,
            "assignment_reference": {
                "test": reference_metrics,
                "max_depth": 5,
                "note": "Date-filter-only raw sums; canonical label mapping matches saved notebook. Not cleaned-data result.",
            },
            "limitations": [
                "One chronological holdout, not independent multi-period backtesting",
                "Offline historical replay assumes prior-day records available before prediction",
                "Anomaly thresholds are heuristic, with no labeled anomaly ground truth",
            ],
        }
        write_json(output / "metrics.json", result)
        return result
    finally:
        spark.stop()
