"""FastAPI application factory; serving never starts Spark or trains a model."""

import hmac
import os
import re
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agent import build_agent
from .analytics import anomalies, daily_rows, trend
from .config import Config, load_config
from .definitions import DEFINITIONS
from .query import QueryError, read_query


class SQLRequest(BaseModel):
    sql: str = Field(min_length=1, max_length=8000)


class AgentRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


def create_app(cfg: Config | None = None) -> FastAPI:
    cfg = cfg or load_config(os.environ.get("TAXI_CONFIG", "configs/local.toml"))
    load_dotenv(cfg.root / ".env", override=False)
    graph = build_agent(cfg, mode=os.environ.get("TAXI_AGENT_MODE", "rules"))
    token = os.environ.get("TAXI_API_TOKEN", "")

    def authorize(authorization: str | None = Header(default=None)):
        if token and not hmac.compare_digest(authorization or "", "Bearer " + token):
            raise HTTPException(status_code=401, detail="Bearer token required")

    app = FastAPI(title="Taxi Data Agent", version="0.1.0")
    router = APIRouter(dependencies=[Depends(authorize)])
    static_dir = Path(__file__).parent / "static"
    app.mount("/assets", StaticFiles(directory=static_dir), name="assets")

    @app.get("/", include_in_schema=False)
    def workspace():
        return FileResponse(static_dir / "index.html", media_type="text/html")

    @app.exception_handler(QueryError)
    async def query_error_handler(request, exc):
        from fastapi.responses import JSONResponse

        return JSONResponse(status_code=400, content={"detail": str(exc)})

    def checked_range(start, end):
        from .analytics import validate_range

        start, end = start or cfg.start_date, end or cfg.end_date
        try:
            validate_range(start, end)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return start, end

    @router.get("/health")
    def health():
        if not cfg.database.exists():
            raise HTTPException(
                status_code=503, detail="Run ETL, training and warehouse build first"
            )
        run = read_query(cfg.database, "SELECT run_id FROM pipeline_run")
        return {
            "status": "ok",
            "run_id": run["rows"][0]["run_id"],
            "agent_mode": os.environ.get("TAXI_AGENT_MODE", "rules"),
            "dataset": "Synthetic demo" if "demo" in cfg.raw_dir.parts else "NYC Yellow Taxi",
            "start_date": cfg.start_date,
            "end_date": cfg.end_date,
        }

    @router.get("/metrics/overview")
    def overview(start: date | None = None, end: date | None = None):
        start, end = checked_range(start, end)
        metrics = read_query(
            cfg.database,
            """SELECT sum(total_amount) AS total_revenue, sum(trip_count) AS total_trips,
                      count(total_amount) AS observed_days,
                      count(*) AS calendar_days,
                      sum(CAST(is_anomaly AS INTEGER)) AS anomaly_days
               FROM fact_daily WHERE pickup_date BETWEEN ? AND ?""",
            [start, end],
        )["rows"][0]
        metrics["requested_days"] = (end - start).days + 1
        metrics["start_date"], metrics["end_date"] = start, end
        return metrics

    @router.get("/metrics/daily")
    def daily(start: date | None = None, end: date | None = None):
        return daily_rows(cfg.database, *checked_range(start, end))

    @router.get("/metrics/trend")
    def trend_route(start: date | None = None, end: date | None = None):
        return trend(cfg.database, *checked_range(start, end))

    @router.get("/metrics/anomalies")
    def anomalies_route(start: date | None = None, end: date | None = None):
        return anomalies(cfg.database, *checked_range(start, end))

    @router.get("/dictionary")
    def dictionary():
        return {"version": "v2-en", "definitions": DEFINITIONS}

    @router.post("/query")
    def query(body: SQLRequest):
        return read_query(cfg.database, body.sql)

    @router.post("/agent/ask")
    def ask(body: AgentRequest):
        result = graph.invoke({"question": body.question}, config={"recursion_limit": 8})
        return {
            key: result[key]
            for key in (
                "answer",
                "status",
                "mode",
                "plan",
                "result",
                "plan_source",
                "repair_attempts",
                "trace",
            )
            if key in result
        }

    @router.get("/charts/{name}")
    def get_chart(name: str):
        if not re.fullmatch(r"[a-f0-9]{32}\.png", name):
            raise HTTPException(status_code=404, detail="Chart not found")
        path = cfg.reports_dir / "charts" / name
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Chart not found")
        return FileResponse(path, media_type="image/png")

    app.include_router(router)
    return app
