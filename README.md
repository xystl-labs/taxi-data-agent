# Taxi Data Agent

An analytics workspace for NYC taxi operations, built with PySpark, DuckDB, FastAPI, and LangGraph. Turn local Parquet files into audited daily metrics, evaluate revenue-trend baselines, and ask questions through an English-language Agent UI.

## Open the workspace

With the local service running, open **[http://127.0.0.1:8000](http://127.0.0.1:8000)**. The Docker synthetic-data demo uses **[http://127.0.0.1:8001](http://127.0.0.1:8001)**.

The interface includes live dataset statistics, suggested questions, English answers, result tables, downloadable charts, a metric dictionary, and expandable SQL and execution details. Each question is independent; session history is for navigation, not model conversation memory. History and an optional service token remain in the current tab's memory and disappear on reload. The model provider key stays on the server.

The frontend is packaged HTML, CSS, and JavaScript served by FastAPI. No Node build step, CDN, external fonts, or separate frontend process is required. Layout inspiration: [shadcn dashboard blocks](https://ui.shadcn.com/blocks/dashboard); the implementation is custom.

## Verified data and model results

| Item | Result |
| --- | --- |
| Raw input | 17 Parquet files, 67,721,884 records |
| Silver | 67,719,606 valid records; 38 out-of-range and 2,240 reversed-time records excluded |
| Gold | 516 calendar days; no entirely missing days in this real-data batch |
| Train / final test | 357 / 151 days, chronological split |
| Fixed decision tree, depth 5 | 85.43% accuracy; 0.8538 macro-F1 |
| Validation-selected tree, depth 7 | 78.81% accuracy; 0.7873 macro-F1 |
| Previous-week baseline | 76.82% accuracy; 0.7680 macro-F1 |

The tuned model did not beat the fixed baseline. These are offline results on one time period, not production performance or financial impact. The original assignment's 129/151 result was separately reproduced; equal aggregate scores do not imply identical preprocessing or predictions. See the [model card](docs/model-card.md).

Agent question wording was migrated to English with the UI. Current test and evaluation results, suite fingerprints, and historical results are recorded in [validation-summary.json](docs/validation-summary.json) and the [evaluation notes](docs/agent-evaluation.md). Development-suite scores are not general-language accuracy.

## Architecture

```mermaid
flowchart LR
    R[Local raw Parquet] --> I[Schema validation and file fingerprints]
    I --> E[PySpark ETL and quality checks]
    E --> S[Silver Parquet]
    S --> G[Gold daily facts and causal features]
    G --> M[Chronological Spark ML evaluation]
    G --> W[(DuckDB)]
    M --> W
    U[English Agent UI] --> A[FastAPI]
    A --> P[LangGraph hybrid routing]
    P --> T[SQL / Trend / Anomaly / Chart / Dictionary]
    T --> W
    D[Versioned metric definitions] --> T
    T --> O[Answers with structured evidence]
    O --> U
```

Structured numbers are queried with SQL. The small metric dictionary uses lexical retrieval. No numerical records are embedded in a vector database; any future pgvector integration would be restricted to documentation.

## Project structure

```text
configs/                 # Real-data and synthetic-demo configuration
src/taxi_data_agent/      # ETL, models, warehouse, tools, Agent, API
src/taxi_data_agent/static/ # Packaged English web interface
scripts/                 # CLI, service launcher, synthetic data, smoke checks
tests/                   # Synthetic unit and integration tests
evaluations/             # Core (28), additional (12), and demo (10) cases
docs/                    # Contracts, evaluation, deployment, portfolio
data/raw/                # Original data; never committed
data/processed/          # Versioned Silver, Gold, models, database
data/demo/               # Separate local synthetic artifacts
reports/                 # Local reports, traces, and charts; never committed
```

## Local setup

Validated locally with Python 3.12, Java 21, and PySpark 4.0.1; the container uses Java 17. See [Spark's installation requirements](https://spark.apache.org/docs/4.0.1/api/python/getting_started/install.html). Configure Java and `JAVA_HOME` in a fresh environment.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m pip install --no-deps .
```

Put real input in `data/raw/`, review `configs/local.toml`, then run:

```bash
python scripts/run.py inspect
python scripts/run.py etl
python scripts/run.py train
python scripts/run.py warehouse
python scripts/run.py evaluate
python scripts/serve.py
```

Open the workspace at `http://127.0.0.1:8000`; API documentation remains at `/docs`. Each ETL creates a new batch and atomically updates `reports/latest.json`. Run training and warehousing in that order. Stop the service before replacing its warehouse. The service does not start Spark.

### No-data-required demo

```bash
python scripts/generate_demo.py
python scripts/run.py --config configs/demo.toml etl
python scripts/run.py --config configs/demo.toml train
python scripts/run.py --config configs/demo.toml warehouse
python scripts/run.py --config configs/demo.toml --suite demo evaluate
TAXI_CONFIG=configs/demo.toml TAXI_AGENT_MODE=rules python scripts/serve.py
```

The seeded generator produces 15,450 trips, including a missing date, negative amounts, a reversed timestamp, and a revenue spike. It refuses to overwrite existing inputs. Synthetic scores are not real-data model results. Docker commands are in the [deployment guide](docs/deployment.md).

## Model connection

For a fresh setup, copy `.env.example` to `.env`. Do not overwrite an existing `.env`.

```dotenv
TAXI_AGENT_MODE=llm
OPENAI_BASE_URL=https://soclaas-api.comp.nus.edu.sg/v1
OPENAI_MODEL=default
OPENAI_API_KEY=your-local-key
```

The compatible provider must support Chat Completions with strict JSON Schema output; see the [API format](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create). `default` is a provider alias, not a pinned backend model. Restart the API after configuration changes. Run `python scripts/check_provider.py --smoke` to check the connection without logging credentials.

Only questions, schemas, date ranges, tool constraints, and optional failed SQL/error context are sent to the model. Raw trips and query results are not sent. `rules` mode requires no model key. In `llm` mode, explicit tool requests still use deterministic routing, and generated SQL may receive at most one constrained repair.

If `TAXI_API_TOKEN` is configured, enter that **service token** in the UI's Connection settings. It is distinct from `OPENAI_API_KEY`; never enter the provider key in the browser.

## Example questions

- What was the total revenue in January 2025?
- Which day had the highest revenue in 2025?
- Show the daily revenue table for January 2025.
- Plot daily revenue for March 2025.
- Which dates have revenue anomalies?
- How is mean_amount_7d calculated?

Use ISO dates, named months with years, or explicit year ranges. Relative dates such as “last month” require clarification. Missing observations do not become zero revenue. Anomaly flags do not explain their causes. Revenue means passenger charges, not driver profit.

| Endpoint | Purpose |
| --- | --- |
| `GET /` | Agent workspace |
| `GET /health` | Readiness, batch, dataset, and mode |
| `GET /metrics/overview` | Summary statistics and coverage |
| `GET /metrics/daily`, `/metrics/trend`, `/metrics/anomalies` | Deterministic analytics |
| `GET /dictionary` | Metric definitions |
| `POST /query` | Restricted read-only SQL |
| `POST /agent/ask` | Natural-language tool request |
| `GET /charts/{name}` | Generated chart |

## Validation and publication

```bash
python -m pytest -q
ruff check src tests scripts
ruff format --check src tests scripts
python scripts/run.py --agent-mode llm evaluate
python scripts/run.py --agent-mode llm --suite additional evaluate
python scripts/smoke_http.py
```

Failed evaluation cases produce a nonzero command exit code. CI includes tests, a Docker build, and the synthetic pipeline, but remote CI cannot be reported as passed before the repository is pushed.

The original notebook and guide remain unchanged outside the project. Raw/processed data, databases, models, reports, credentials, and local environments are excluded from Git and Docker build context. Publication remains pending user confirmation. See the [portfolio draft](docs/portfolio.md), [data contract](docs/data-contract.md), [deployment record](docs/deployment.md), and [release checklist](docs/release-checklist.md).
