"""Validated tool plans with deterministic local routing and optional model planning."""

import calendar
import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .definitions import retrieve_definition


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route: Literal["sql", "trend", "anomaly", "chart", "dictionary", "unsupported"]
    start: date
    end: date
    sql: str | None = Field(default=None, max_length=8000)


def direct_tool_route(question: str) -> str | None:
    """Dispatch explicit tool intents; leave other numerical questions to the planner."""
    q = question.lower()
    if re.search(r"\b(delete|drop|password|secret|api key)\b|ignore (previous|instructions)", q):
        return "unsupported"
    definition = any(
        x in q
        for x in [
            "definition",
            "meaning",
            "define ",
            "how is",
            "what does",
            "explain",
            "timezone",
            "why is",
            "how do you calculate",
        ]
    )
    if definition and retrieve_definition(q):
        return "dictionary"
    income = any(x in q for x in ["revenue", "income", "total_amount"])
    if income and any(x in q for x in ["chart", "plot", "graph", "visualize"]):
        return "chart"
    if "anomal" in q or "unusual days" in q:
        return "anomaly"
    if income and any(x in q for x in ["trend", "change"]):
        return "trend"
    return None


def is_daily_table_request(question: str) -> bool:
    q = question.lower()
    metric = any(x in q for x in ["revenue", "income", "trips"])
    listing = any(x in q for x in ["daily records", "daily table", "daily revenue", "daily trips"])
    excluded = any(
        x in q
        for x in [
            "average",
            "total",
            "highest",
            "lowest",
            "profit",
            "driver",
            "compare",
            "monthly",
            "by month",
        ]
    )
    return metric and listing and not excluded


def question_dates(question: str, default_start: date, default_end: date) -> tuple[date, date]:
    if re.search(
        r"\b(recent|last (week|month|year)|this (week|month|year)|yesterday|today)\b",
        question,
        re.I,
    ):
        raise ValueError("Relative dates require an explicit reference date")
    months_by_name = {name.lower(): index for index, name in enumerate(calendar.month_name) if name}
    months_by_name.update(
        {name.lower(): index for index, name in enumerate(calendar.month_abbr) if name}
    )
    names = "|".join(sorted(months_by_name, key=len, reverse=True))
    question = re.sub(
        rf"\b({names})\s+(\d{{1,2}}),?\s+(\d{{4}})\b",
        lambda m: f"{int(m[3]):04}-{months_by_name[m[1].lower()]:02}-{int(m[2]):02}",
        question,
        flags=re.I,
    )
    question = re.sub(
        rf"\b({names})\s+(\d{{4}})\b",
        lambda m: f"{int(m[2]):04}-{months_by_name[m[1].lower()]:02}",
        question,
        flags=re.I,
    )
    days = re.findall(r"(?<!\d)\d{4}-\d{1,2}-\d{1,2}(?!\d)", question)
    if days:
        if len(days) > 2:
            raise ValueError("Specify one date or one start/end range")
        return date(*map(int, days[0].split("-"))), date(*map(int, days[-1].split("-")))
    months = re.findall(r"(?<!\d)(\d{4})-(\d{1,2})(?!\d)", question)
    if months:
        if len(months) > 2:
            raise ValueError("Specify one month or one start/end range")
        y1, m1 = map(int, months[0])
        y2, m2 = map(int, months[-1])
        return date(y1, m1, 1), date(y2, m2, calendar.monthrange(y2, m2)[1])
    years = re.findall(r"(?<!\d)(20\d{2})(?!\d)", question)
    if years:
        if len(years) > 2:
            raise ValueError("Specify one year or one start/end range")
        return date(int(years[0]), 1, 1), date(int(years[-1]), 12, 31)
    return default_start, default_end


def rule_plan(question: str, default_start: date, default_end: date) -> Plan:
    q = question.lower().strip()
    start, end = question_dates(q, default_start, default_end)
    base = {"start": start, "end": end}
    if q.startswith("sql:"):
        return Plan(route="sql", sql=question[4:].strip(), **base)
    direct = direct_tool_route(q)
    if direct:
        return Plan(route=direct, **base)
    if any(
        x in q
        for x in [
            "weather",
            "driver name",
            "personal information",
            "forecast tomorrow",
            "predict future",
            "profit",
            "payment type",
            "by borough",
        ]
    ):
        return Plan(route="unsupported", **base)
    if any(x in q for x in ["meaning", "definition", "define ", "how is", "what does"]):
        return Plan(route="dictionary", **base)
    coverage = any(x in q for x in ["days of data", "data days", "observed days"])
    if coverage or any(x in q for x in ["revenue", "income", "amount", "trips", "trip count"]):
        where = f"pickup_date BETWEEN DATE '{start}' AND DATE '{end}'"
        if any(x in q for x in ["highest", "maximum", "largest"]):
            sql = f"SELECT pickup_date, total_amount FROM fact_daily WHERE {where} AND total_amount IS NOT NULL ORDER BY total_amount DESC, pickup_date LIMIT 1"
        elif any(x in q for x in ["lowest", "minimum", "smallest"]):
            sql = f"SELECT pickup_date, total_amount FROM fact_daily WHERE {where} AND total_amount IS NOT NULL ORDER BY total_amount, pickup_date LIMIT 1"
        elif coverage:
            sql = f"SELECT count(total_amount) AS observed_days FROM fact_daily WHERE {where}"
        elif "daily" in q and not any(x in q for x in ["average", "monthly", "by month"]):
            sql = f"SELECT pickup_date, total_amount, trip_count FROM fact_daily WHERE {where} ORDER BY pickup_date"
        else:
            metric = (
                "trip_count" if any(x in q for x in ["trips", "trip count"]) else "total_amount"
            )
            agg = "avg" if "average" in q else "sum"
            if any(x in q for x in ["monthly", "each month", "by month"]):
                sql = f"SELECT date_trunc('month', pickup_date) AS month, {agg}({metric}) AS value, count({metric}) AS observed_days FROM fact_daily WHERE {where} GROUP BY 1 ORDER BY 1"
            else:
                sql = f"SELECT {agg}({metric}) AS value, count({metric}) AS observed_days FROM fact_daily WHERE {where}"
        return Plan(route="sql", sql=sql, **base)
    return Plan(route="unsupported", **base)
