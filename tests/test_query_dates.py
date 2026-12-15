from datetime import date

import duckdb

from taxi_data_agent.query import read_query, scope_sql_dates


def test_generated_sql_cannot_expand_requested_dates(tmp_path):
    db = tmp_path / "scoped.duckdb"
    with duckdb.connect(str(db)) as con:
        con.execute("CREATE TABLE fact_daily(pickup_date DATE, total_amount INTEGER)")
        con.execute("INSERT INTO fact_daily VALUES ('2025-01-01',10), ('2025-02-01',999)")
    sql = scope_sql_dates(
        "SELECT sum(total_amount) AS amount FROM fact_daily f", date(2025, 1, 1), date(2025, 1, 31)
    )
    assert read_query(db, sql)["rows"] == [{"amount": 10}]
