"""Conservative SQL gate plus DuckDB read-only and external-access restrictions."""

from datetime import date
from pathlib import Path
from threading import Timer

import duckdb
import sqlglot
from sqlglot import exp

TABLES = {
    "fact_daily",
    "dim_date",
    "fact_prediction",
    "metric_definitions",
    "model_metrics",
    "pipeline_run",
}
FUNCTIONS = {
    "SUM",
    "AVG",
    "MIN",
    "MAX",
    "COUNT",
    "ROUND",
    "ABS",
    "CAST",
    "COALESCE",
    "EXTRACT",
    "DATE_TRUNC",
    "TIMESTAMP_TRUNC",
    "YEAR",
    "MONTH",
    "AND",
    "OR",
}


class QueryError(ValueError):
    pass


def validate_sql(sql: str) -> str:
    if len(sql) > 8000:
        raise QueryError("SQL too long")
    try:
        statements = sqlglot.parse(sql, read="duckdb")
    except sqlglot.errors.ParseError as exc:
        raise QueryError("Invalid SQL syntax") from exc
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        raise QueryError("Only one SELECT statement is permitted")
    tree = statements[0]
    if len(list(tree.find_all(exp.Select))) != 1 or tree.find(exp.With) or tree.find(exp.Subquery):
        raise QueryError("Subqueries and CTEs are not supported")
    tables = list(tree.find_all(exp.Table))
    if not 1 <= len(tables) <= 2:
        raise QueryError("Query must use one or two approved tables")
    if len({table.name.lower() for table in tables}) != len(tables):
        raise QueryError("Self joins are not supported")
    for table in tables:
        if (
            not isinstance(table.this, exp.Identifier)
            or table.name.lower() not in TABLES
            or table.db
            or table.catalog
        ):
            raise QueryError("Only approved analytics tables may be queried")
    for function in tree.find_all(exp.Func):
        if function.sql_name() not in FUNCTIONS:
            raise QueryError(f"Function not allowed: {function.sql_name()}")
    if tree.args.get("into") or tree.args.get("locks"):
        raise QueryError("SELECT must be read-only")
    return tree.sql(dialect="duckdb")


def scope_sql_dates(sql: str, start: date, end: date) -> str:
    """Constrain all dated tables using trusted parsed dates; keep the SQL gate intact."""
    tree = sqlglot.parse_one(validate_sql(sql), read="duckdb")
    date_columns = {
        "fact_daily": "pickup_date",
        "fact_prediction": "pickup_date",
        "dim_date": "date",
    }
    for table in tree.find_all(exp.Table):
        name = table.name.lower()
        if name not in date_columns:
            continue
        column = exp.column(date_columns[name], table=table.alias_or_name, quoted=True)
        predicate = exp.Between(
            this=column,
            low=exp.Cast(this=exp.Literal.string(start.isoformat()), to=exp.DataType.build("DATE")),
            high=exp.Cast(this=exp.Literal.string(end.isoformat()), to=exp.DataType.build("DATE")),
        )
        tree = tree.where(predicate)
    return validate_sql(tree.sql(dialect="duckdb"))


def read_query(database: Path, sql: str, params: list | None = None, limit: int = 200) -> dict:
    canonical = validate_sql(sql)
    if not database.is_file():
        raise QueryError("Analytics database is not ready")
    limit = max(1, min(limit, 1000))
    con = duckdb.connect(
        str(database),
        read_only=True,
        config={
            "enable_external_access": "false",
            "autoload_known_extensions": "false",
            "autoinstall_known_extensions": "false",
            "threads": "1",
            "memory_limit": "128MB",
        },
    )
    timer = Timer(3.0, con.interrupt)
    try:
        con.execute("SET lock_configuration = true")
        timer.start()
        cursor = con.execute(
            f"SELECT * FROM ({canonical}) AS bounded_result LIMIT {limit + 1}", params or []
        )
        names = [column[0] for column in cursor.description]
        if len(names) != len(set(names)):
            raise QueryError("Duplicate column names; use unique aliases")
        rows = cursor.fetchall()
        return {
            "columns": names,
            "rows": [dict(zip(names, row)) for row in rows[:limit]],
            "truncated": len(rows) > limit,
            "sql": canonical,
        }
    except duckdb.Error as exc:
        raise QueryError("Query failed: check columns, types or execution limit") from exc
    finally:
        timer.cancel()
        timer.join() if timer.ident is not None else None
        con.close()
