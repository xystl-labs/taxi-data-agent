"""Versioned English metric definitions shared by the warehouse, API and retrieval."""

DEFINITIONS = [
    {
        "name": "total_amount",
        "title": "Daily revenue",
        "unit": "USD",
        "definition": "Sum of total_amount for valid Silver trips by pickup date: total charges to passengers, excluding cash tips. Negative amounts are retained. This is not driver net income or profit. Stored as decimal(20,2).",
        "aliases": "revenue income amount charges",
    },
    {
        "name": "trip_count",
        "title": "Valid trips",
        "unit": "trips",
        "definition": "Number of valid trip records in Silver. This does not guarantee citywide completeness. Records are not deduplicated using an incomplete natural key.",
        "aliases": "trips count records",
    },
    {
        "name": "amount_trend",
        "title": "Revenue trend label",
        "unit": "category",
        "definition": "Increasing when today's revenue exceeds the previous day's revenue; otherwise Decreasing, including ties. The label is null if either day's revenue is unknown.",
        "aliases": "trend label flat tie Increasing Decreasing",
    },
    {
        "name": "mean_amount_7d",
        "title": "Historical seven-day average",
        "unit": "USD",
        "definition": "Average revenue over the seven calendar days T-7 through T-1, excluding day T. Null if any of those seven days is missing.",
        "aliases": "rolling average mean seven-day",
    },
    {
        "name": "anomaly_score",
        "title": "Revenue anomaly score",
        "unit": "z-score",
        "definition": "Current revenue minus the preceding 28-day mean, divided by the preceding 28-day sample standard deviation. Requires 28 observed historical days and positive standard deviation. Absolute scores above 3 are flagged. This is a retrospective indicator, not a same-day prediction feature or a causal explanation.",
        "aliases": "anomaly z-score detection",
    },
    {
        "name": "pickup_date",
        "title": "Business date",
        "unit": "date",
        "definition": "Local calendar date from the source timezone-naive pickup timestamp, using the America/New_York business convention. timestamp_ntz is not treated as UTC and converted. Timezone-aware sources require a separate adapter.",
        "aliases": "date timezone pickup",
    },
    {
        "name": "has_observations",
        "title": "Observed date",
        "unit": "boolean",
        "definition": "True if at least one valid trip exists on the date. Dates without records retain null revenue, not zero. Observed records do not prove that all source records have arrived.",
        "aliases": "missing completeness coverage",
    },
    {
        "name": "prediction",
        "title": "Next-day trend prediction",
        "unit": "category",
        "definition": "Predicts the target day's trend using previously observed actuals: 0=Decreasing, 1=Increasing. Chronological splits support a rolling one-step offline evaluation, not a 151-day open-loop forecast or proof of real-time availability.",
        "aliases": "prediction model accuracy leakage",
    },
    {
        "name": "rejected_trip_count",
        "title": "Rejected trips by date",
        "unit": "trips",
        "definition": "Records assignable to an in-range date but rejected for invalid amounts or pickup/dropoff times. Missing pickup timestamps and out-of-range records appear in the global quality report instead.",
        "aliases": "rejected cleaning quality",
    },
]


def retrieve_definition(question: str, limit: int = 3) -> list[dict]:
    question = question.lower()
    scored = []
    for entry in DEFINITIONS:
        terms = [entry["name"], entry["title"], *entry["aliases"].split()]
        score = sum(len(term) for term in terms if term.lower() in question)
        if score:
            scored.append((score, entry))
    return [
        dict(entry, source="metric_definitions:v2-en")
        for _, entry in sorted(scored, key=lambda pair: -pair[0])[:limit]
    ]
