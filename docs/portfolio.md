# Portfolio and resume draft

The following statements describe measured local results. Agent evaluation scores refer to specific development suites; they do not establish accuracy on arbitrary questions. Publishing the repository does not establish a production deployment or a passing CI run.

## Resume

**Taxi Data Agent — Taxi Operations Analytics Platform**

- Built a PySpark Raw–Silver–Gold pipeline over 67.7 million taxi records, producing data quality reports, input fingerprints, and daily metrics and features across 516 calendar days.
- Evaluated a Spark ML decision tree against majority, previous-day, and previous-week baselines with chronological splits; the fixed baseline achieved 85.43% accuracy and 0.8538 macro-F1 on 151 held-out days, compared with 78.81% accuracy for the validation-selected model.
- Implemented DuckDB analytics, FastAPI endpoints, and a hybrid LangGraph workflow with restricted read-only SQL, bounded query repair, trend/anomaly analysis, charts, and versioned metric retrieval.
- Built an interactive analytics UI with live dataset summaries, question history, evidence tables, chart downloads, and SQL execution details; packaged the workspace with Docker Compose and synthetic end-to-end checks.

Use the current [validation summary](validation-summary.json) for test and evaluation counts rather than freezing a changing count into the resume.

## Demo sequence

1. Open the workspace and identify the real or synthetic dataset and its date coverage.
2. Ask for January 2025 revenue and expand the executed SQL and result table.
3. Plot March 2025 revenue in the synthetic demo to demonstrate a missing-date gap and partial-coverage status.
4. Ask for unusual dates and explain that a historical z-score does not establish causality.
5. Open the dictionary and explain why the seven-day mean excludes the current date.
6. Show the fixed and validation-selected model comparison, including the weaker tuned result.
7. Demonstrate a rejected write request and a future range with no observations.

Do not claim production accuracy, business-revenue improvement, universal 100% LLM accuracy, cloud production deployment, or remote CI success. A successful local Docker run and a passing development suite have specific, narrower meanings.
