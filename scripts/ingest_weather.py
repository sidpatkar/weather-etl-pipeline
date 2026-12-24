"""
Loads one day of hourly weather for 5 Dutch cities from the Open-Meteo API into
PostgreSQL or S3, depending on PIPELINE_TARGET.

Called daily by Airflow, or by hand from the repo root:
    python -m scripts.ingest_weather [YYYY-MM-DD]     (default: yesterday, UTC)
"""

import logging
import sys
import time
from datetime import date, timedelta

import requests

from scripts import open_meteo
from scripts.storage import RunRecord, Storage, get_storage, utc_now

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

CITIES = {
    "Amsterdam":  {"lat": 52.3676, "lon": 4.9041},
    "Rotterdam":  {"lat": 51.9225, "lon": 4.4792},
    "The Hague":  {"lat": 52.0705, "lon": 4.3007},
    "Utrecht":    {"lat": 52.0907, "lon": 5.1214},
    "Eindhoven":  {"lat": 51.4416, "lon": 5.4697},
}  # fmt: skip


def load_city_day(
    storage: Storage, session: requests.Session, city: str, target_date: str, run_id: str
) -> RunRecord:
    """Extract, archive, validate and load one city-day. Always leaves a run record."""
    lat, lon = CITIES[city]["lat"], CITIES[city]["lon"]
    started_at, clock = utc_now(), time.monotonic()
    extracted = loaded = 0
    error = None

    try:
        body = open_meteo.fetch(session, lat, lon, target_date)
        # Archived before validation, so a response that breaks the load can be inspected.
        storage.save_raw(city, target_date, body)
        rows = open_meteo.parse(body, city, lat, lon, target_date)
        extracted = len(rows)
        loaded = storage.load_hourly(city, target_date, rows)
        logger.info("%s %s: loaded %d rows", target_date, city, loaded)
    except Exception as e:
        # One city must not stop the others; run() fails the task once all were tried.
        logger.exception("%s %s failed", target_date, city)
        error = f"{type(e).__name__}: {e}"

    record = RunRecord(
        run_id=run_id,
        logical_date=date.fromisoformat(target_date),
        city=city,
        status="failed" if error else "success",
        rows_extracted=extracted,
        rows_loaded=loaded,
        started_at=started_at,
        duration_seconds=round(time.monotonic() - clock, 3),
        error=error,
    )
    storage.record_run(record)
    return record


def run(
    execution_date: str | None = None, run_id: str | None = None, storage: Storage | None = None
) -> int:
    """Load every city for one date. Returns the rows loaded, raises if any city failed."""
    target_date = execution_date or (utc_now().date() - timedelta(days=1)).isoformat()
    run_id = run_id or f"manual__{utc_now().isoformat(timespec='seconds')}"
    storage = storage or get_storage()

    with open_meteo.build_session() as session:
        records = [load_city_day(storage, session, city, target_date, run_id) for city in CITIES]

    failed = [f"{r.city} ({r.error})" for r in records if r.error]
    if failed:
        raise RuntimeError(f"Ingestion for {target_date} failed for: {'; '.join(failed)}")

    total = sum(r.rows_loaded for r in records)
    logger.info("Ingestion complete: %d rows for %s", total, target_date)
    return total


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)
