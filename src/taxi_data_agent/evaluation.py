"""Execute the versioned question suite; no claim of LLM quality in rules mode."""

import hashlib
import json
import math
import os
import time
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

from .agent import build_agent
from .config import Config
from .io import write_json
from .query import read_query


def same_value(actual, expected) -> bool:
    if isinstance(actual, (int, float, Decimal)) and isinstance(expected, (int, float, Decimal)):
        return math.isclose(float(actual), float(expected), rel_tol=1e-9, abs_tol=0.005)
    if isinstance(actual, (date, datetime)) and isinstance(expected, (date, datetime)):
        return str(actual).split(" ")[0] == str(expected).split(" ")[0]
    return actual == expected


def rows_match(actual: list[dict], expected: list[dict], coverage: dict | None = None) -> bool:
    """Check values independently of model aliases; require every expected value."""
    if len(actual) != len(expected):
        return False
    for got, want in zip(actual, expected):
        required = dict(want)
        if "value" in required and "observed_days" in required:
            count = required.pop("observed_days")
            if not coverage or coverage.get("observed_days") != count:
                return False
        unused = list(got.values())
        for value in required.values():
            index = next((i for i, item in enumerate(unused) if same_value(item, value)), None)
            if index is None:
                return False
            unused.pop(index)
    return True


def evaluate_agent(cfg: Config, mode: str = "rules", suite: str = "questions") -> dict:
    if suite not in {"questions", "additional", "demo"}:
        raise ValueError("Unknown evaluation suite")
    case_file = cfg.root / "evaluations" / f"{suite}.json"
    cases = json.loads(case_file.read_text())
    suffix = "" if suite == "questions" else f"-{suite}"
    graph = build_agent(cfg, mode=mode)
    results = []
    for case in cases:
        start = time.perf_counter()
        answer = graph.invoke({"question": case["question"]}, config={"recursion_limit": 8})
        result = answer.get("result", {})
        rows = result.get("evidence", {}).get("rows", [])
        checks = {"status": answer["status"] == case["status"]}
        if "route" in case:
            checks["route"] = answer.get("plan", {}).get("route") == case["route"]
        if "oracle" in case:
            expected = read_query(cfg.database, case["oracle"])["rows"]
            checks["data"] = rows_match(rows, expected, result.get("coverage"))
        if "rows" in case:
            checks["row_count"] = len(rows) == case["rows"]
        if "observed_days" in case:
            checks["coverage"] = result.get("observed_days") == case["observed_days"]
        if "definition" in case:
            checks["retrieval"] = case["definition"] in [
                r["name"] for r in result.get("definitions", [])
            ]
        if case.get("chart"):
            path = cfg.reports_dir / "charts" / Path(result.get("chart_url", "missing")).name
            checks["chart"] = path.is_file() and path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
        results.append(
            {
                "id": case["id"],
                "question": case["question"],
                "passed": all(checks.values()),
                "checks": checks,
                "latency_ms": round((time.perf_counter() - start) * 1000, 1),
                "actual_status": answer["status"],
                "actual_route": answer.get("plan", {}).get("route"),
                "actual_plan": answer.get("plan"),
                "answer": answer.get("answer"),
                "returned_rows": rows,
                "coverage": result.get("coverage"),
                "plan_source": answer.get("plan_source"),
                "repair_attempts": answer.get("repair_attempts", 0),
                "trace": answer.get("trace", []),
            }
        )
        write_json(cfg.reports_dir / f"agent-evaluation-{mode}{suffix}-progress.json", results)
        print(
            f"Evaluation {len(results)}/{len(cases)} {case['id']}: {answer['status']}, passed={results[-1]['passed']}",
            flush=True,
        )
    report = {
        "mode": mode,
        "evaluator_version": "2-values-and-coverage",
        "suite": suite,
        "suite_sha256": hashlib.sha256(case_file.read_bytes()).hexdigest(),
        "configured_model": os.environ.get("OPENAI_MODEL") if mode == "llm" else None,
        "provider_host": urlparse(os.environ.get("OPENAI_BASE_URL", "")).hostname
        if mode == "llm"
        else None,
        "evaluated_at": datetime.now(UTC),
        "total": len(results),
        "passed": sum(r["passed"] for r in results),
        "plan_source_counts": {
            source: sum(r["plan_source"] == source for r in results)
            for source in sorted({r["plan_source"] for r in results if r["plan_source"]})
        },
        "repair_attempts": sum(r["repair_attempts"] for r in results),
        "scope": "Versioned supported questions, numerical oracles, retrieval, safety, missing data and chart artifacts. Not a general-language benchmark.",
        "results": results,
    }
    write_json(cfg.reports_dir / f"agent-evaluation-{mode}{suffix}.json", report)
    timestamp = report["evaluated_at"].strftime("%Y%m%dT%H%M%S.%fZ")
    write_json(cfg.reports_dir / f"agent-evaluation-{mode}{suffix}-{timestamp}.json", report)
    return report
