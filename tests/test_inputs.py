from datetime import datetime

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from taxi_data_agent.io import inspect_inputs


def test_empty_directory(tmp_path):
    with pytest.raises(ValueError, match="No Parquet"):
        inspect_inputs(tmp_path)


def test_missing_and_invalid_schema(tmp_path):
    path = tmp_path / "bad.parquet"
    pq.write_table(pa.table({"total_amount": [2.0]}), path)
    with pytest.raises(ValueError, match="missing required"):
        inspect_inputs(tmp_path)
    pq.write_table(
        pa.table(
            {
                "total_amount": ["two"],
                "tpep_pickup_datetime": [datetime(2025, 1, 1)],
                "tpep_dropoff_datetime": [datetime(2025, 1, 1)],
            }
        ),
        path,
    )
    with pytest.raises(ValueError, match="invalid type"):
        inspect_inputs(tmp_path)


def test_manifest_and_hash(tmp_path):
    pq.write_table(
        pa.table(
            {
                "total_amount": [2.0],
                "tpep_pickup_datetime": [datetime(2025, 1, 1)],
                "tpep_dropoff_datetime": [datetime(2025, 1, 1)],
            }
        ),
        tmp_path / "valid.parquet",
    )
    manifest = inspect_inputs(tmp_path)
    assert manifest[0]["rows"] == 1
    assert len(manifest[0]["sha256"]) == 64
