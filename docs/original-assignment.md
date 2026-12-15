# Original assignment and engineering changes

The guide and notebook are historical reference material, not new project instructions. The user's engineering requirements govern this project. Both original files remain unchanged outside the repository.

## Sources

- `assignment_2_student_guide.docx`: data on pages 2–3, preparation/target/training on pages 4–5, evaluation on page 6. Page references were checked through local rendering.
- `assignment_2_Liao_Xingyu.ipynb`: 33 cells, counted from 1 including Markdown cells. Saved output records a historical run; it was not treated as fresh verification.
- Course restrictions on libraries, Decision Tree only, Google Drive, CSV submission, deadlines, and interviews do not authorize or constrain the new engineering workflow.

This document initially described a static review. Subsequent independent pipeline runs have now verified the real-data scale and reproduced the reference test result; current evidence is in the [model card](model-card.md) and [validation summary](validation-summary.json).

## Original task

NYC Yellow Taxi monthly Parquet, January 2025 through May 2026, is aggregated by pickup date into A(T), the sum of `total_amount`. Before T, predict:

```text
A(T) > A(T-1)  -> Increasing
A(T) <= A(T-1) -> Decreasing, including ties
```

A missing comparison amount must leave the label unknown. Same-day revenue may construct an outcome after the fact, but cannot be a prediction input. Weekday and month are known in advance.

The saved schema contains timezone-naive pickup/dropoff timestamps and a double amount. Additional source columns are not universally required for the daily-revenue pipeline. See the [data contract](data-contract.md) for implemented schema, monetary precision, and date conventions.

## Notebook flow

1. Cells 6–9 read Parquet from hardcoded Colab/Drive locations, derive pickup dates, count basic quality issues, and filter the date range.
2. Cells 10–11 aggregate daily amounts and inspect counts, boundaries, nulls, and NaNs.
3. Cells 12–18 build the label and eight lag/calendar features.
4. Cells 19–22 drop incomplete model rows, coalesce/export CSV, reload a saved schema, and compare using bidirectional `exceptAll`.
5. Cells 23–24 define 2025 training and January–May 2026 testing.
6. Cells 26–29 fit StringIndexer, OneHotEncoder, VectorAssembler, and DecisionTreeClassifier on training data only, with `maxDepth=5`, `maxBins=16`, `seed=42`.
7. Cells 31–33 report accuracy and independently count correct test predictions.

## Feature correspondence

| Feature | Historical dependency |
| --- | --- |
| `previous_day_amount` | A(T-1) |
| `amount_lag_2` | A(T-2) |
| `amount_lag_7` | A(T-7) |
| `previous_day_trend` | A(T-1), A(T-2) |
| `previous_week_trend` | A(T-7), A(T-8) |
| `mean_amount_7d` | Previous seven rows in the notebook; seven complete calendar days in the project |
| `day_of_week`, `month` | Known calendar attributes of T |

The original row offsets assume continuous dates. Its rolling mean can use partial history. The new pipeline explicitly constructs the calendar and requires complete windows, while retaining warmup dates in business tables.

## Historical outputs and verification

Saved outputs showed 67,721,884 raw rows, 38 out-of-range rows, 516 dates, 508 feature-complete samples, 357 training days, and 151 test days. The saved test result was 129 correct / 22 incorrect, or 85.43%; training accuracy was approximately 85.99%. Fixed label encoding is Decreasing=0 and Increasing=1.

The independent assignment-reference run reproduced the 129/151 aggregate score. The cleaned baseline and reference happen to share that score; this does not establish identical records or daily predictions.

## Implemented engineering changes

- Configurable input contracts and per-file fingerprints replace hardcoded paths.
- Silver/Gold Parquet and quality reports replace a notebook-only CSV workflow.
- Invalid times and nonfinite amounts are excluded; negative/high amounts are flagged and retained.
- Decimal money, complete calendars, null-preserving features, and causal-window tests make semantics explicit.
- Chronological validation and three simple baselines complement precision, recall, F1, and confusion matrices.
- DuckDB, FastAPI, LangGraph, a web interface, and Docker make the result demonstrable without modifying coursework artifacts.

Unknown source arrival delays, data completeness, and the absence of independent multi-period backtesting remain limitations.
