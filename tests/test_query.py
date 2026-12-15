import duckdb
import pytest

from taxi_data_agent.query import QueryError, read_query, validate_sql


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM fact_daily",
        "SELECT * FROM fact_daily; DROP TABLE fact_daily",
        "SELECT * FROM read_csv('/etc/passwd')",
        "SELECT * FROM duckdb_tables()",
        "SELECT * FROM information_schema.tables",
        "ATTACH '/tmp/other.db' AS stolen",
        "SELECT getenv('OPENAI_API_KEY') FROM fact_daily",
        "SELECT * FROM secret_table",
        "WITH x AS (SELECT * FROM fact_daily) SELECT * FROM x",
        "SELECT (SELECT 1) FROM fact_daily",
        "COPY fact_daily TO '/tmp/leak.csv'",
        "SELECT repeat('x',1000000000) FROM fact_daily",
    ],
)
def test_reject_unsafe_sql(sql):
    with pytest.raises(QueryError):
        validate_sql(sql)


def test_readonly_and_row_limit(tmp_path):
    db = tmp_path / "test.duckdb"
    with duckdb.connect(str(db)) as con:
        con.execute("CREATE TABLE fact_daily AS SELECT i AS total_amount FROM range(250) t(i)")
    result = read_query(db, "SELECT * FROM fact_daily ORDER BY total_amount")
    assert len(result["rows"]) == 200 and result["truncated"]
    assert read_query(db, "SELECT sum(total_amount) AS total FROM fact_daily")["rows"][0][
        "total"
    ] == sum(range(250))
    with pytest.raises(QueryError):
        read_query(
            db, "SELECT * FROM fact_daily a JOIN fact_daily b ON a.total_amount=b.total_amount"
        )
