"""Parquet contracts and small, atomic JSON artifacts."""

import hashlib
import json
import uuid
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from pyspark.sql import functions as F

REQUIRED = {"tpep_pickup_datetime", "tpep_dropoff_datetime", "total_amount"}


def inspect_inputs(raw_dir: Path, hash_files: bool = True) -> list[dict]:
    files = sorted(raw_dir.glob("*.parquet"))
    if not files:
        raise ValueError(f"No Parquet files found in {raw_dir}")
    manifest = []
    for path in files:
        parquet = pq.ParquetFile(path)
        schema = parquet.schema_arrow
        missing = REQUIRED - set(schema.names)
        if missing:
            raise ValueError(f"{path.name}: missing required columns {sorted(missing)}")
        for name in REQUIRED:
            dtype = schema.field(name).type
            valid = (
                pa.types.is_timestamp(dtype)
                if name != "total_amount"
                else pa.types.is_integer(dtype)
                or pa.types.is_floating(dtype)
                or pa.types.is_decimal(dtype)
            )
            if not valid:
                raise ValueError(f"{path.name}: invalid type for {name}: {dtype}")
            if pa.types.is_timestamp(dtype) and dtype.tz is not None:
                raise ValueError(
                    f"{path.name}: timezone-aware timestamps need an explicit conversion policy"
                )
        item = {
            "file": path.name,
            "bytes": path.stat().st_size,
            "rows": parquet.metadata.num_rows,
            "schema": str(schema),
        }
        if hash_files:
            with path.open("rb") as handle:
                item["sha256"] = hashlib.file_digest(handle, "sha256").hexdigest()
        manifest.append(item)
    return manifest


def read_trips(spark, raw_dir: Path, manifest: list[dict]):
    """Normalize each file independently so numeric schema drift is explicit."""
    frames = []
    for item in manifest:
        frame = spark.read.parquet(str(raw_dir / item["file"]))
        frames.append(
            frame.select(
                F.col("tpep_pickup_datetime").cast("timestamp_ntz").alias("pickup_at"),
                F.col("tpep_dropoff_datetime").cast("timestamp_ntz").alias("dropoff_at"),
                F.col("total_amount").cast("double").alias("amount_raw"),
                F.lit(item["file"]).alias("source_file"),
            )
        )
    result = frames[0]
    for frame in frames[1:]:
        result = result.unionByName(frame)
    return result


def json_default(value):
    if isinstance(value, (date, datetime, Path)):
        return str(value)
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(f"Cannot serialize {type(value)}")


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
    try:
        tmp.write_text(
            json.dumps(value, ensure_ascii=False, indent=2, default=json_default, allow_nan=False)
            + "\n"
        )
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
