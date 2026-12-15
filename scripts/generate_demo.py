"""Generate reproducible synthetic trips; never writes into data/raw."""

import math
import random
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq


def main():
    output = Path(__file__).resolve().parents[1] / "data/demo/raw"
    if output.exists() and list(output.glob("*.parquet")):
        raise SystemExit(
            "Synthetic files already exist; use them or choose a fresh demo directory."
        )
    output.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)
    months = defaultdict(list)
    start, end = date(2025, 1, 1), date(2026, 5, 31)
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        if day == date(2025, 3, 15):
            continue  # Deliberately missing source day: must not become zero revenue.
        for i in range(30):
            pickup = datetime.combine(day, time(8)) + timedelta(minutes=i * 10)
            amount = (
                30 + 6 * math.sin(offset * 2 * math.pi / 7) + offset * 0.01 + rng.uniform(-2, 2)
            )
            if day == date(2025, 6, 15):
                amount *= 3
            if i == 0 and offset % 31 == 0:
                amount = -5.0
            dropoff = pickup + timedelta(minutes=15)
            if day == date(2025, 2, 1) and i == 1:
                dropoff = pickup - timedelta(minutes=1)
            months[day.strftime("%Y-%m")].append(
                {
                    "tpep_pickup_datetime": pickup,
                    "tpep_dropoff_datetime": dropoff,
                    "total_amount": round(amount, 2),
                }
            )
    for month, rows in months.items():
        pq.write_table(pa.Table.from_pylist(rows), output / f"synthetic_{month}.parquet")
    print(f"Generated {sum(map(len, months.values()))} synthetic trips in {output}")


if __name__ == "__main__":
    main()
