# Agent evaluation

The Agent combines deterministic tool routing with optional OpenAI-compatible planning through SoCLaaS. The configured `default` model is an alias, not a pinned backend version. Current results and suite hashes are in [validation-summary.json](validation-summary.json); local detailed reports are in `reports/`.

## Suites and interpretation

- `questions.json`: 28 core development cases covering numeric queries, extrema, monthly/daily tables, trends, anomalies, charts, definitions, missing data, invalid dates, and rejected SQL.
- `additional.json`: 12 additional development cases, originally fixed before their first live execution.
- `demo.json`: 10 cases for the synthetic generator's deliberate missing date, with explicit `partial` and `no_data` expectations.

All active prompts are now English. This wording change creates new suite fingerprints: previous scores describe the previous wording and are retained as history rather than silently relabeled as English results. Numerical SQL oracles and safety expectations are preserved. Development cases are not an independent blind benchmark or a universal accuracy estimate.

The English UI update passed 45 automated tests. Fresh English real-data runs passed 28/28 in rules mode, 28/28 in hybrid LLM mode, and 12/12 in the additional hybrid suite. Thirteen cases used initial model planning. Browser checks covered an English numerical answer, executed SQL, chart rendering, the dictionary, no-data handling, and desktop/mobile layouts. The project owner subsequently ran the updated English container demo and confirmed 10/10 cases and a working UI. The local HTTP report records all four smoke checks passing. These manual container confirmations are distinguished from agent-executed tests in the validation summary.

The evaluator checks status, route, numerical values, requested coverage, row counts, dictionary sources, and PNG signatures as applicable. Aliases may differ; expected values must still match, with a small floating-point tolerance. Any failed case makes the CLI exit nonzero.

## Routing and repair

Explicit dictionary, chart, trend, and anomaly intents go directly to their tools. Recognizable daily-table requests use local planning. Recognizable numerical requests check data availability before model planning. Responses identify `plan_source`, `repair_attempts`, and execution events.

Model-generated SQL may receive one repair after validation/execution failure. The repair sees the original question, rejected SQL, and error context, but no query results or raw trips. The same read-only and date constraints apply again. Explicit `SQL:` requests never use model repair. Provider failures are reported, not hidden by a success response.

ISO dates and named English months are parsed locally. Explicit user dates override model dates. Invalid/reversed dates are rejected; relative dates require an explicit reference range. Natural-language SQL receives trusted date predicates after allowlist validation. DuckDB remains read-only, with external access disabled.

## Historical results before the English UI

The initial evaluator recorded 12/28, partly due to fixed-alias false negatives. A values-and-coverage evaluator and date constraints produced 24/28. Hybrid routing subsequently produced 28/28 core and 12/12 additional cases, with 13 cases actually calling model planning and zero live repair attempts. These are hybrid-system outcomes, not 40 independent model-only answers. Mock tests cover repair success, repeated rejection, provider outage, and no-repair paths.

An initial run of the real-data core suite on synthetic input scored 25/28 because three queries correctly returned `partial` for the deliberately missing date while the real-data assertions expected complete coverage. That report is retained. The dedicated demo suite initially scored 9/10, exposing a real chart-status defect; fixing the implementation produced 10/10 without relaxing its assertions.

## Reproduction

```bash
python scripts/run.py --agent-mode rules evaluate
python scripts/run.py --agent-mode llm evaluate
python scripts/run.py --agent-mode llm --suite additional evaluate
python scripts/run.py --config configs/demo.toml --suite demo evaluate
```

Live model commands use the configured provider and may consume its quota. Reports preserve timestamps, suite hashes, provider host, model alias, sources, SQL, returned values, and checks, but not keys. Historical reports remain unchanged. No repeated-run stability study, independent language benchmark, or guarantee across provider model changes is claimed.
