"""Deterministic analytics tools; every result carries its query and coverage."""

import uuid
from datetime import date
from pathlib import Path

from .query import read_query


def validate_range(start: date, end: date):
    if start > end:
        raise ValueError("Start date must not exceed end date")
    if (end - start).days > 3660:
        raise ValueError("Date range exceeds ten years")


def daily_rows(database: Path, start: date, end: date) -> dict:
    validate_range(start, end)
    result = read_query(
        database,
        """SELECT pickup_date, total_amount, trip_count, amount_trend,
                        mean_amount_7d, anomaly_score, is_anomaly, has_observations
                        FROM fact_daily WHERE pickup_date BETWEEN ? AND ? ORDER BY pickup_date""",
        [start, end],
        limit=1000,
    )
    result["requested_range"] = [start, end]
    return result


def trend(database: Path, start: date, end: date) -> dict:
    data = daily_rows(database, start, end)
    rows = data["rows"]
    observed = [r for r in rows if r["total_amount"] is not None]
    complete = len(observed) == (end - start).days + 1 and not data["truncated"]
    if not observed:
        return {
            "status": "no_data",
            "summary": "No revenue observations are available in this date range.",
            "evidence": data,
        }
    first, last = observed[0], observed[-1]
    change = float(last["total_amount"] - first["total_amount"])
    pct = change / float(first["total_amount"]) * 100 if first["total_amount"] != 0 else None
    return {
        "status": "ok" if complete else "partial",
        "observed_days": len(observed),
        "first_observed_date": first["pickup_date"],
        "last_observed_date": last["pickup_date"],
        "first_amount": first["total_amount"],
        "last_amount": last["total_amount"],
        "change_amount": change,
        "change_percent": pct if complete else None,
        "summary": "This compares the first and last observed dates. It does not imply a continuous daily trend or explain its cause.",
        "evidence": data,
    }


def anomalies(database: Path, start: date, end: date) -> dict:
    validate_range(start, end)
    data = read_query(
        database,
        """SELECT pickup_date, total_amount, anomaly_score, rejected_trip_count
                     FROM fact_daily WHERE pickup_date BETWEEN ? AND ? AND is_anomaly = true
                     ORDER BY pickup_date""",
        [start, end],
        limit=1000,
    )
    coverage = read_query(
        database,
        """SELECT count(*) AS calendar_days,
                         count(anomaly_score) AS scored_days FROM fact_daily
                         WHERE pickup_date BETWEEN ? AND ?""",
        [start, end],
    )
    return {
        "status": "ok" if coverage["rows"][0]["scored_days"] else "no_data",
        "summary": "Flags dates with an absolute historical 28-day z-score above 3. This is not a diagnosis of the cause.",
        "coverage": coverage["rows"][0],
        "evidence": data,
    }


def chart(database: Path, output: Path, start: date, end: date) -> dict:
    data = daily_rows(database, start, end)
    observed_days = sum(r["total_amount"] is not None for r in data["rows"])
    if not observed_days:
        return {
            "status": "no_data",
            "summary": "No revenue observations are available to plot in this range.",
            "evidence": data,
        }
    complete = observed_days == (end - start).days + 1 and not data["truncated"]
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    fig = Figure(figsize=(10, 4), layout="constrained")
    FigureCanvasAgg(fig)
    axes = fig.subplots()
    axes.plot(
        [r["pickup_date"] for r in data["rows"]],
        [
            float(r["total_amount"]) if r["total_amount"] is not None else float("nan")
            for r in data["rows"]
        ],
        color="#147d92",
        linewidth=1.2,
        label="Daily amount",
    )
    axes.set(title="Taxi revenue — observed records", xlabel="Pickup date", ylabel="USD")
    axes.grid(alpha=0.2)
    fig.autofmt_xdate()
    output.mkdir(parents=True, exist_ok=True)
    name = uuid.uuid4().hex + ".png"
    fig.savefig(output / name, dpi=140)
    return {
        "status": "ok" if complete else "partial",
        "observed_days": observed_days,
        "chart_url": f"/charts/{name}",
        "summary": "Daily revenue chart generated. Missing dates remain gaps. "
        + (
            "Coverage is incomplete or truncated; only returned records are shown."
            if not complete
            else ""
        ),
        "evidence": data,
    }
