# Deployment and acceptance

## Local workspace

Activate `.venv`, complete ETL → train → warehouse, then run `python scripts/serve.py`. Open `http://127.0.0.1:8000` for the Agent UI or `/docs` for the API reference. It binds to loopback only and does not start Spark. Stop with Ctrl+C.

For a new environment, copy `.env.example` to `.env`; do not overwrite an existing configuration. The template defaults to `rules` mode, requiring no model key. `llm` mode requires a compatible strict-JSON-Schema Chat Completions endpoint. Restart after configuration changes. `.env` is excluded from Git and the image.

The public UI shell and static assets contain no data or credentials. If `TAXI_API_TOKEN` is set, all data, Agent, dictionary, and chart endpoints require Bearer authentication. Enter the service token in Connection settings; it remains in tab memory only. Never enter the model provider key into the UI. API schemas remain public. Public production deployment would additionally need TLS, ingress rate limits, auditing, and concurrency controls; these are not claimed as implemented.

## Docker synthetic demo

The standalone `compose.demo.yaml` uses project name `taxi-data-agent-demo`, rules mode, isolated volumes, and `127.0.0.1:8001`. No real inputs or model credentials are needed.

```bash
docker compose -f compose.demo.yaml build
docker compose -f compose.demo.yaml run --rm --entrypoint python pipeline scripts/generate_demo.py
docker compose -f compose.demo.yaml run --rm pipeline etl
docker compose -f compose.demo.yaml run --rm pipeline train
docker compose -f compose.demo.yaml run --rm pipeline warehouse
docker compose -f compose.demo.yaml run --rm pipeline --suite demo evaluate
docker compose -f compose.demo.yaml up -d --wait api
python scripts/smoke_http.py --url http://127.0.0.1:8001
```

Open `http://127.0.0.1:8001`. The final HTTP script uses Python with the project dependencies installed. The generator refuses to overwrite existing synthetic input. Data stays in project-prefixed `demo_data` and `demo_reports` volumes. On later runs, reuse the input rather than rerunning the generator. Stop the API before rebuilding its database.

Stop with `docker compose -f compose.demo.yaml down`; this preserves volumes. Do not add `-v` when results must be retained. After code/UI changes, rebuild and run `up -d --wait api`. After definition changes, stop the API, run `warehouse`, then restart it to refresh stored dictionary entries.

## Real-data Docker path

The real-data Compose workflow is separate from the native database and demo volumes. Prepare `data/raw/` and `.env`, then:

```bash
docker compose build
docker compose --profile pipeline run --rm pipeline etl
docker compose --profile pipeline run --rm pipeline train
docker compose --profile pipeline run --rm pipeline warehouse
docker compose up -d --wait api
```

Raw input is mounted read-only. The API's processed-data volume is read-only; reports are writable for charts. Native output is not automatically imported into these volumes, so the first deployment requires the container pipeline. If port 8000 is occupied, prefix the startup command with `TAXI_HTTP_PORT=8002`. Allow at least 4 GB runtime memory. Do not print expanded Compose configuration where it could expose `.env` values; `docker compose config --quiet` validates it without displaying them.

## Acceptance scope

The original Docker acceptance on 2026-12-14 used Docker Desktop 4.102.0 / Engine 29.10.1 on Linux ARM64. Batch `20261214T090807Z-a9baf7d3` contained 15,450 synthetic trips, 15,449 valid trips, 516 calendar days with one missing day, and 755 model predictions. Build, ETL, training, warehousing, health checks, 10 demo cases, and HTTP checks passed. UID 10001, absence of `.env`, read-only data, and writable reports were checked.

The UI update has its own validation record in [validation-summary.json](validation-summary.json). Historical images/reports do not automatically verify later changes. Real-data full container reprocessing, other CPU architectures, and public deployment remain outside the verified scope.

The container UI update was subsequently completed manually by the project owner. They confirmed a successful build, warehouse counts of 516 daily facts / 516 dates / 755 predictions, 10/10 demo cases, a healthy container, and a working UI answer on port 8001. The local `reports/http-smoke-8001.json` also records successful health, numerical consistency, write rejection, and chart-download checks for the synthetic batch. This acceptance uses synthetic data and rules mode; real-data LLM validation is recorded separately.

For future updates that reuse existing synthetic inputs and processed data:

```bash
docker compose -f compose.demo.yaml build
docker compose -f compose.demo.yaml run --rm pipeline warehouse
docker compose -f compose.demo.yaml run --rm pipeline --suite demo evaluate
docker compose -f compose.demo.yaml up -d --wait api
python scripts/smoke_http.py --url http://127.0.0.1:8001
```

CI defines tests, image building, the synthetic pipeline, demo evaluation, and HTTP checks. Check [GitHub Actions](https://github.com/xystl-labs/taxi-data-agent/actions) for remote run results; the local acceptance record does not establish that CI passed.

## Publication

Do not commit coursework, raw or processed data, databases, models, reports, `.env`, `.venv`, or `.tools`. Publish only code, documentation, configuration templates, lock files, tests, evaluation cases, and the synthetic generator. Git ignore rules do not protect already-tracked or force-added files.

No Git initialization, remote configuration, or push is performed without the user's publication confirmation. Review staged filenames and sizes before release. Follow the [release checklist](release-checklist.md) to publish an explicitly reviewed file set.
