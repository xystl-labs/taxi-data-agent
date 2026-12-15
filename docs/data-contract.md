# Data contract and metric definitions

## Input and quality rules

Every Parquet file must contain `tpep_pickup_datetime`, `tpep_dropoff_datetime`, and `total_amount`. Times must be timezone-naive Arrow timestamps; amounts may be integer, float, or Decimal. String parsing and timezone conversion are not implicit. Extra source columns are allowed; Silver keeps the analytical core and quality flags.

Each file is inspected independently and recorded with name, byte count, row count, schema, and SHA256. Core types are normalized before combining files, avoiding unintended schema merges across monthly inputs.

| Condition | Action |
| --- | --- |
| Missing required field, incompatible type, empty input directory | Fail with an explicit error |
| Missing pickup timestamp or out-of-range date | Exclude and count |
| Missing dropoff or dropoff before pickup | Exclude and count; zero duration is not currently rejected |
| Null, NaN, infinite, or uncastable amount | Exclude and count |
| Negative amount | Flag and retain; do not assume an error or refund |
| Absolute amount above the configured threshold, default USD 1,000 | Flag and retain; diagnostic threshold only |
| Potential duplicates | Do not deduplicate on incomplete time/amount keys; no reliable unique trip key is available |

Rule counts can overlap. The rejected total counts distinct records and must not be computed by summing every rule count. Raw files remain read-only. Rejections are reproducible from raw files and rules. Silver is partitioned by month and stores money as `decimal(20,2)`, with Spark cast rounding. Assignment-reference sums separately retain double precision.

The business date is the local date of the timezone-naive pickup timestamp under the America/New_York convention; it is not reinterpreted as UTC. Record arrival times are unknown.

## Gold and calendar coverage

A complete calendar is left-joined to daily aggregates. Dates without valid trips retain null revenue, not zero. Labels and historical windows remain unknown when required data is missing. `has_observations=true` proves the existence of valid observations, not complete source delivery.

| Field | Definition |
| --- | --- |
| `total_amount` | Sum of valid daily passenger charges; not net income or profit |
| `trip_count` | Valid record count |
| `rejected_trip_count` | Rejected records assignable to the date; unassignable dates appear in global quality reports |
| `negative_amount_count`, `high_amount_count` | Amount flags among valid records |
| `amount_trend` | Increasing if current amount exceeds yesterday; otherwise Decreasing, including ties; null if either is unknown |
| `previous_day_amount`, `amount_lag_2`, `amount_lag_7` | Calendar-aligned historical amounts |
| `previous_day_trend`, `previous_week_trend` | Historical trends, excluding the current label |
| `mean_amount_7d` | Mean over T-7 through T-1, requiring all seven days |
| `day_of_week` | Spark encoding: Sunday=1, Saturday=7; the date dimension separately uses ISO Monday=1 |
| `anomaly_score` | Current revenue relative to the preceding 28-day sample mean and standard deviation; requires complete history and positive standard deviation |
| `is_anomaly` | Absolute score above 3; null when unscorable |

Anomaly scores describe observed outcomes and cannot be used as same-day historical prediction features or evidence of causality. Charts preserve missing-date gaps and return partial coverage when appropriate.

TLC defines `total_amount` as the total charged to passengers, excluding cash tips. See the [official Yellow Taxi data dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf), consulted in its 2026-11-05 version. The pipeline requires only the core fields present in the provided files.

## Warehouse

| Table | Grain / primary key | Contents |
| --- | --- | --- |
| `dim_date` | One day / `date` | Year, month, ISO weekday, weekend |
| `fact_daily` | One day / `pickup_date` | Amount, trips, historical features, quality and anomaly metrics |
| `fact_prediction` | Date × model / `(pickup_date, model)` | Test label, prediction, split |
| `model_metrics` | Model / `model` | Evaluation JSON |
| `metric_definitions` | Metric / `name` | English definitions, units, aliases |
| `pipeline_run` | Batch / `run_id` | Quality summary and provenance |

Related dates come from the same Gold data. Primary keys are enforced; additional foreign keys are not. Model warmup days remain in daily facts. A warehouse rebuild writes a temporary database, replaces the destination atomically, and retains `.previous` for local recovery.

Read-only DuckDB connections disable external access and extension autoloading/installation, then lock settings. SQL accepts a single SELECT, approved functions, and at most two allowlisted tables; it rejects self-joins, subqueries, CTEs, writes, and file functions. Defaults: 200 result rows, three-second interrupt, one thread, and 128 MB memory. These controls are not a substitute for production ingress authentication, concurrency controls, or auditing.

The canonical dictionary is `definitions.py`, also materialized in DuckDB. Numerical records are not stored in a vector database.
