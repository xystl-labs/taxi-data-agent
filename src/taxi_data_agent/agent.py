"""LangGraph plan → execute → answer workflow with bounded, read-only tools."""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import analytics
from .config import Config
from .definitions import retrieve_definition
from .llm import PlannerUnavailable, llm_plan
from .planner import Plan, direct_tool_route, is_daily_table_request, question_dates, rule_plan
from .query import QueryError, read_query, scope_sql_dates


class State(TypedDict, total=False):
    question: str
    plan: dict
    result: dict
    status: str
    answer: str
    mode: str
    plan_source: str
    repair_attempts: int
    validation_error: str
    trace: list[dict]


def build_agent(cfg: Config, mode: str = "rules", planner=None, repairer=None):
    if mode not in {"rules", "llm"}:
        raise ValueError("Agent mode must be rules or llm")

    def plan_node(state):
        try:
            direct = direct_tool_route(state["question"])
            start, end = (
                (cfg.start_date, cfg.end_date)
                if direct == "dictionary"
                else question_dates(state["question"], cfg.start_date, cfg.end_date)
            )
            analytics.validate_range(start, end)
            # Explicit SQL is a user-supplied query, not a request for model interpretation.
            if state["question"].strip().lower().startswith(("sql:", "sql: ")):
                plan = Plan(
                    route="sql", start=start, end=end, sql=state["question"].strip()[4:].strip()
                )
                return {
                    "plan": plan.model_dump(),
                    "mode": mode,
                    "status": "planned",
                    "plan_source": "explicit_sql",
                    "repair_attempts": 0,
                    "trace": [],
                }
            if direct:
                plan = Plan(route=direct, start=start, end=end)
                return {
                    "plan": plan.model_dump(),
                    "mode": mode,
                    "status": "planned",
                    "plan_source": "tool_router",
                    "repair_attempts": 0,
                    "trace": [],
                }
            # Check availability locally for recognizable numerical requests. Missing data
            # is a database condition, not an unsupported capability decided by an LLM.
            recognized = rule_plan(state["question"], start, end)
            if is_daily_table_request(state["question"]) and recognized.route == "sql":
                return {
                    "plan": recognized.model_dump(),
                    "mode": mode,
                    "status": "planned",
                    "plan_source": "table_router",
                    "repair_attempts": 0,
                    "trace": [],
                }
            if mode == "llm" and recognized.route == "sql":
                count = read_query(
                    cfg.database,
                    "SELECT count(total_amount) AS observed_days FROM fact_daily WHERE pickup_date BETWEEN ? AND ?",
                    [start, end],
                )["rows"][0]["observed_days"]
                if count == 0:
                    return {
                        "plan": recognized.model_dump(),
                        "mode": mode,
                        "status": "planned",
                        "plan_source": "availability_precheck",
                        "repair_attempts": 0,
                        "trace": [],
                    }
            plan_fn = planner or (llm_plan if mode == "llm" else rule_plan)
            plan = plan_fn(state["question"], cfg.start_date, cfg.end_date)
            # The explicit user date range is authoritative, even if the model changes it.
            plan = plan.model_copy(update={"start": start, "end": end})
            return {
                "plan": plan.model_dump(),
                "mode": mode,
                "status": "planned",
                "plan_source": mode,
                "repair_attempts": 0,
                "trace": [],
            }
        except PlannerUnavailable:
            return {
                "mode": mode,
                "status": "unavailable",
                "answer": "The planning service is unavailable. Check the local API configuration.",
            }
        except QueryError:
            return {
                "mode": mode,
                "status": "unavailable",
                "answer": "The analytics database is unavailable. Check the warehouse status.",
            }
        except ValueError:
            return {
                "mode": mode,
                "status": "invalid_request",
                "answer": "Invalid dates or tool parameters. Please specify a valid start and end date.",
            }

    def execute_node(state):
        if state["status"] != "planned":
            return {}
        plan = Plan.model_validate(state["plan"])
        try:
            if plan.route == "sql":
                if not plan.sql:
                    raise QueryError("Missing SELECT")
                natural_query = not state["question"].strip().lower().startswith(("sql:", "sql: "))
                sql = scope_sql_dates(plan.sql, plan.start, plan.end) if natural_query else plan.sql
                result = read_query(cfg.database, sql)
                status = "ok" if result["rows"] else "no_data"
                # Aggregates over an empty range may return a row containing NULL or a zero count.
                if result["rows"] and result["rows"][0].get("observed_days") == 0:
                    status = "no_data"
                coverage = None
                if natural_query:
                    coverage = read_query(
                        cfg.database,
                        "SELECT count(total_amount) AS observed_days FROM fact_daily WHERE pickup_date BETWEEN ? AND ?",
                        [plan.start, plan.end],
                    )["rows"][0]
                    if coverage["observed_days"] == 0:
                        status = "no_data"
                    elif coverage["observed_days"] < (plan.end - plan.start).days + 1:
                        status = "partial"
                result = {"status": status, "evidence": result, "coverage": coverage}
            elif plan.route == "dictionary":
                entries = retrieve_definition(state["question"])
                result = {"status": "ok" if entries else "no_data", "definitions": entries}
            elif plan.route == "trend":
                result = analytics.trend(cfg.database, plan.start, plan.end)
            elif plan.route == "anomaly":
                result = analytics.anomalies(cfg.database, plan.start, plan.end)
            elif plan.route == "chart":
                result = analytics.chart(
                    cfg.database, cfg.reports_dir / "charts", plan.start, plan.end
                )
            else:
                result = {
                    "status": "unsupported",
                    "summary": "I can query revenue, analyze trends and anomalies, create charts, and explain metrics. This request is outside the supported analytics scope.",
                }
            return {"result": result, "status": result["status"]}
        except QueryError as exc:
            trace = state.get("trace", []) + [
                {
                    "stage": "sql_validation_or_execution",
                    "attempt": state.get("repair_attempts", 0) + 1,
                    "status": "rejected",
                    "error": str(exc),
                }
            ]
            can_repair = (
                mode == "llm"
                and state.get("plan_source") == "llm"
                and state.get("repair_attempts", 0) == 0
                and (repairer is not None or planner is None)
            )
            if can_repair:
                return {"status": "retryable", "validation_error": str(exc), "trace": trace}
            return {
                "status": "rejected",
                "trace": trace,
                "result": {
                    "summary": "The query was rejected or failed. Only restricted, read-only analytical SQL is supported."
                },
            }

    def repair_node(state):
        original = Plan.model_validate(state["plan"])
        context = {"previous_sql": original.sql, "validation_error": state["validation_error"]}
        try:
            fn = repairer or llm_plan
            repaired = fn(state["question"], original.start, original.end, repair_context=context)
            if repaired.route != "sql" or not repaired.sql:
                return {
                    "status": "rejected",
                    "repair_attempts": 1,
                    "answer": "The model could not produce an allowed query. No other tools were executed.",
                }
            repaired = repaired.model_copy(update={"start": original.start, "end": original.end})
            return {
                "plan": repaired.model_dump(),
                "status": "planned",
                "repair_attempts": 1,
                "trace": state.get("trace", [])
                + [{"stage": "sql_repair", "status": "candidate_generated"}],
            }
        except PlannerUnavailable:
            return {
                "status": "unavailable",
                "repair_attempts": 1,
                "answer": "The query failed validation and the repair service is unavailable. Unsafe SQL was not executed.",
            }

    def answer_node(state):
        if "answer" in state:
            return {}
        result = state.get("result", {})
        if "definitions" in result:
            answer = (
                "\n".join(f"{x['title']}: {x['definition']}" for x in result["definitions"])
                or "No matching metric definition was found."
            )
        elif state["status"] == "no_data":
            answer = "There are no available observations or not enough historical data in this range. This does not mean zero revenue or no anomalies."
        elif state.get("plan", {}).get("route") == "trend" and "observed_days" in result:
            answer = (
                f"{result['first_observed_date']} to {result['last_observed_date']}, "
                f"{result['observed_days']} observed days; revenue changed by {result['change_amount']:,.2f} USD between the first and last observed dates. "
            )
            if result["change_percent"] is not None:
                answer += f"Change relative to the first day: {result['change_percent']:.2f}%. "
            if state["status"] == "partial":
                answer += "Coverage is incomplete; only observed dates are compared. "
            answer += result["summary"]
        elif state.get("plan", {}).get("route") == "anomaly" and "coverage" in result:
            answer = (
                f"{result['coverage']['scored_days']} days have sufficient history for anomaly scoring; "
                f"{len(result['evidence']['rows'])} flagged dates. " + result["summary"]
            )
        elif "summary" in result:
            answer = result["summary"]
        else:
            evidence = result.get("evidence", {})
            rows = evidence.get("rows", [])
            preview = rows[:5]
            answer = "Query result: " + "; ".join(
                ", ".join(f"{key}={value}" for key, value in row.items()) for row in preview
            )
            if len(rows) > 5:
                answer += f". Returned {len(rows)} rows; the summary shows the first five. "
            if evidence.get("truncated"):
                answer += "The result reached the row limit. Please narrow the date range. "
            if state["status"] == "partial":
                answer += "Coverage is incomplete; results include observed records only."
        return {"answer": answer}

    graph = StateGraph(State)
    graph.add_node("plan_request", plan_node)
    graph.add_node("execute_tool", execute_node)
    graph.add_node("repair_sql", repair_node)
    graph.add_node("format_answer", answer_node)
    graph.add_edge(START, "plan_request")
    graph.add_edge("plan_request", "execute_tool")
    graph.add_conditional_edges(
        "execute_tool",
        lambda state: "repair_sql" if state["status"] == "retryable" else "format_answer",
    )
    graph.add_conditional_edges(
        "repair_sql",
        lambda state: "execute_tool" if state["status"] == "planned" else "format_answer",
    )
    graph.add_edge("format_answer", END)
    return graph.compile()
