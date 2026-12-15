from dataclasses import replace

import duckdb
import pytest

from taxi_data_agent.config import load_config
from taxi_data_agent.runtime import create_spark


@pytest.fixture(scope="session")
def spark():
    session = create_spark(replace(load_config(), spark_master="local[1]"))
    yield session
    session.stop()


@pytest.fixture
def cfg(tmp_path):
    cfg = replace(
        load_config(), processed_dir=tmp_path / "processed", reports_dir=tmp_path / "reports"
    )
    cfg.database.parent.mkdir(parents=True)
    with duckdb.connect(str(cfg.database)) as con:
        con.execute("""CREATE TABLE fact_daily AS SELECT DATE '2025-01-01' AS pickup_date,
                    100.00::DECIMAL(20,2) AS total_amount, 2 AS trip_count, 'Increasing' AS amount_trend,
                    NULL::DOUBLE AS mean_amount_7d, NULL::DOUBLE AS anomaly_score,
                    NULL::BOOLEAN AS is_anomaly, true AS has_observations, 0 AS rejected_trip_count""")
        con.execute("CREATE TABLE pipeline_run AS SELECT 'fixture' AS run_id")
    return cfg
