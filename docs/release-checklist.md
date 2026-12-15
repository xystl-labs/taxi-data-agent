# Release checklist

## Ready locally

- Modular ETL, quality rules, complete date calendars, causal features, model baselines, and DuckDB have been validated on the real input.
- The English workspace and all data endpoints retain the intended authentication boundary.
- 45 automated tests passed; English development suites passed 28/28 rules, 28/28 hybrid core, and 12/12 hybrid additional cases.
- The owner completed the updated Docker demo: build, warehouse refresh, 10/10 demo evaluation, healthy startup, UI answer, and HTTP smoke checks.
- Publication candidates were checked against Git ignore rules and local credential values; datasets, credentials, environments, model artifacts, and coursework were excluded.
- Dependency consistency, Python lint/format, JavaScript syntax, and local documentation links were checked.

Detailed local audit artifacts live in `reports/` and are intentionally not published. The public [validation summary](validation-summary.json) identifies the source and limits of each result.

## Review before the first push

1. Confirm the exact existing `taxi-data-agent` repository URL and whether it already contains files or commits. Do not assume an empty remote or force-push over existing history.
2. Confirm the intended repository visibility. Publishing code publicly does not publish the ignored local datasets or credentials.
3. Obtain explicit approval for publication before initializing/configuring Git and pushing this checkout.
4. Stage an explicit list of project files and inspect `git diff --cached --name-only`, `git diff --cached --stat`, and `git diff --cached --check`.
5. Check `git ls-files`: no `.env` except the empty template, raw/processed files, reports except directory placeholders, Parquet/CSV, databases, serialized models, notebook/guide, `.venv`, or `.tools`.
6. Review the first commit and push only to the confirmed repository and branch. Reconcile existing remote history without destructive overwrites.

Do not run `git add -f`. Ignore rules cannot remove files that are already tracked. The absence of a project license does not grant downstream users broad reuse rights; select a license before advertising the repository as freely reusable open-source software.

## Verify after publication

- Open GitHub Actions and inspect the actual run. Local tests are not proof that remote CI passed.
- Check Python tests, image build, fresh synthetic generation, ETL, training, warehouse, demo evaluation, API health, and HTTP smoke stages.
- The local container was Linux ARM64. The configured GitHub runner may use another architecture; report portability only after that run passes.
- Inspect the rendered README, diagram, links, and file list on GitHub.
- Retain the distinction between development-suite success, offline model metrics, and production performance.

No real dataset, provider secret, or production deployment is required for the synthetic CI workflow.
