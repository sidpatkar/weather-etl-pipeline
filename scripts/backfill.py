"""
Reloads a range of dates, then rebuilds and tests only those dates in dbt:
    python -m scripts.backfill 2026-11-01 2026-11-30

Safe to repeat: every date is overwritten, never duplicated.
"""

import argparse
import json
import subprocess
from datetime import date, timedelta
from pathlib import Path

from scripts.ingest_weather import logger, run
from scripts.storage import utc_now

DBT_PROJECT = Path(__file__).resolve().parent.parent / "dbt" / "weather_dbt"


def dates_between(start: date, end: date) -> list[str]:
    if start > end:
        raise ValueError(f"start {start} is after end {end}")
    return [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]


def backfill(start: date, end: date) -> int:
    run_id = f"backfill__{utc_now().isoformat(timespec='seconds')}"
    total, failed = 0, []
    for day in dates_between(start, end):
        try:
            total += run(day, run_id)
        except RuntimeError:  # already logged and recorded per city
            failed.append(day)
    if failed:
        raise RuntimeError(f"Backfill incomplete, dbt not run. Failed dates: {', '.join(failed)}")
    logger.info("Backfill loaded %d rows for %s to %s", total, start, end)

    load_window = json.dumps({"start_date": start.isoformat(), "end_date": end.isoformat()})
    subprocess.run(
        ["dbt", "build", "--project-dir", str(DBT_PROJECT), "--profiles-dir", str(DBT_PROJECT),
         "--vars", load_window],
        check=True,
    )  # fmt: skip
    return total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", type=date.fromisoformat, help="first date, YYYY-MM-DD")
    parser.add_argument("end", type=date.fromisoformat, help="last date, inclusive")
    args = parser.parse_args()
    backfill(args.start, args.end)
