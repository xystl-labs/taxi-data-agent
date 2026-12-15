from datetime import date
from pathlib import Path

import duckdb

from taxi_data_agent.analytics import chart


def test_chart_reports_missing_coverage_without_replacing_zero(cfg):
    with duckdb.connect(str(cfg.database)) as con:
        con.execute("""INSERT INTO fact_daily (pickup_date, total_amount, has_observations)
                       VALUES (DATE '2025-01-02', NULL, false),
                              (DATE '2025-01-03', 0, true)""")
    output = cfg.reports_dir / "charts"
    result = chart(cfg.database, output, date(2025, 1, 1), date(2025, 1, 3))
    assert result["status"] == "partial"
    assert result["observed_days"] == 2
    assert "Coverage is incomplete" in result["summary"]
    assert result["evidence"]["rows"][1]["total_amount"] is None
    assert result["evidence"]["rows"][2]["total_amount"] == 0
    assert (output / Path(result["chart_url"]).name).read_bytes().startswith(b"\x89PNG")
    assert chart(cfg.database, output, date(2025, 1, 3), date(2025, 1, 3))["status"] == "ok"
    assert chart(cfg.database, output, date(2025, 1, 2), date(2025, 1, 2))["status"] == "no_data"
