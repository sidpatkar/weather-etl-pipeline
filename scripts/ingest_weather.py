"""
Pulls hourly weather data from the Open-Meteo API for 5 Dutch cities
and loads it into PostgreSQL (raw.weather_hourly).

Can be run standalone or called by Airflow:
    python scripts/ingest_weather.py
"""

import os
import logging
from datetime import datetime, timedelta

import requests
import psycopg2
from psycopg2.extras import execute_values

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
}

API_BASE_URL = "https://api.open-meteo.com/v1/forecast"
HOURLY_VARIABLES = [
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "wind_speed_10m",
    "wind_direction_10m",
    "weather_code",
]


def get_db_connection():
    return psycopg2.connect(
        host=os.getenv("WAREHOUSE_HOST", "localhost"),
        port=os.getenv("WAREHOUSE_PORT", "5432"),
        dbname=os.getenv("WAREHOUSE_DB", "weather_warehouse"),
        user=os.getenv("WAREHOUSE_USER", "warehouse"),
        password=os.getenv("WAREHOUSE_PASSWORD", "warehouse"),
    )


def fetch_weather_data(city: str, lat: float, lon: float, date: str) -> list[dict]:
    """Fetch one day of hourly weather data for a single city."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": ",".join(HOURLY_VARIABLES),
        "start_date": date,
        "end_date": date,
        "timezone": "UTC",
    }

    logger.info(f"Fetching weather data for {city} on {date}")
    response = requests.get(API_BASE_URL, params=params, timeout=30)
    response.raise_for_status()

    hourly = response.json()["hourly"]

    rows = []
    for i, timestamp in enumerate(hourly["time"]):
        rows.append({
            "city": city,
            "latitude": lat,
            "longitude": lon,
            "timestamp_utc": timestamp,
            "temperature_c": hourly["temperature_2m"][i],
            "humidity_pct": hourly["relative_humidity_2m"][i],
            "precipitation_mm": hourly["precipitation"][i],
            "wind_speed_kmh": hourly["wind_speed_10m"][i],
            "wind_direction": hourly["wind_direction_10m"][i],
            "weather_code": hourly["weather_code"][i],
        })

    logger.info(f"  Got {len(rows)} hourly records for {city}")
    return rows


def load_to_postgres(rows: list[dict]):
    """Bulk insert rows into raw.weather_hourly. Skips duplicates via ON CONFLICT."""
    if not rows:
        logger.warning("No rows to load!")
        return

    conn = get_db_connection()
    try:
        cur = conn.cursor()

        values = [
            (
                r["city"], r["latitude"], r["longitude"], r["timestamp_utc"],
                r["temperature_c"], r["humidity_pct"], r["precipitation_mm"],
                r["wind_speed_kmh"], r["wind_direction"], r["weather_code"],
            )
            for r in rows
        ]

        insert_sql = """
            INSERT INTO raw.weather_hourly (
                city, latitude, longitude, timestamp_utc,
                temperature_c, humidity_pct, precipitation_mm,
                wind_speed_kmh, wind_direction, weather_code
            )
            VALUES %s
            ON CONFLICT (city, timestamp_utc) DO NOTHING
        """

        execute_values(cur, insert_sql, values)
        conn.commit()
        logger.info(f"Loaded {len(values)} rows into raw.weather_hourly")

    except Exception as e:
        conn.rollback()
        logger.error(f"Database error: {e}")
        raise
    finally:
        conn.close()


def run(execution_date: str | None = None):
    """Main entry point. Defaults to yesterday if no date is provided."""
    if execution_date is None:
        target_date = (datetime.utcnow() - timedelta(days=1)).strftime("%Y-%m-%d")
    else:
        target_date = execution_date

    logger.info(f"Starting weather ingestion for {target_date}")
    logger.info(f"Cities: {', '.join(CITIES.keys())}")

    all_rows = []
    for city, coords in CITIES.items():
        try:
            rows = fetch_weather_data(city, coords["lat"], coords["lon"], target_date)
            all_rows.extend(rows)
        except requests.RequestException as e:
            logger.error(f"Failed to fetch data for {city}: {e}")

    if all_rows:
        load_to_postgres(all_rows)
    else:
        logger.error("No data fetched for any city!")
        raise RuntimeError("Ingestion failed: no data fetched")

    logger.info(f"Ingestion complete: {len(all_rows)} total rows for {target_date}")


if __name__ == "__main__":
    run()
