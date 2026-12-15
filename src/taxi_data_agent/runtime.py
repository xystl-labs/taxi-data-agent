"""Spark lifecycle and local JDK discovery; never changes system configuration."""

import os
import sys

from pyspark.sql import SparkSession

from .config import Config


def create_spark(cfg: Config) -> SparkSession:
    if not os.environ.get("JAVA_HOME"):
        candidates = sorted((cfg.root / ".tools").glob("jdk-*/Contents/Home"))
        if candidates:
            os.environ["JAVA_HOME"] = str(candidates[-1])
    os.environ.setdefault("SPARK_LOCAL_IP", "127.0.0.1")
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    local_dir = cfg.root / ".spark-local"
    local_dir.mkdir(exist_ok=True)
    spark = (
        SparkSession.builder.master(cfg.spark_master)
        .appName("TaxiDataAgent")
        .config("spark.driver.memory", cfg.driver_memory)
        .config("spark.ui.enabled", "false")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.sql.session.timeZone", cfg.timezone)
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.local.dir", str(local_dir))
        .config("spark.sql.warehouse.dir", str(local_dir / "warehouse"))
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    return spark
