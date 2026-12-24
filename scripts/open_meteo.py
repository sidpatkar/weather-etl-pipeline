"""Open-Meteo client: fetch one city-day and check it still has the shape we expect."""

import json
import logging
from datetime import UTC, date, datetime, timedelta

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
# Same models and response shape as the forecast API, but kept from 2022 onwards.
HISTORICAL_URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"
FORECAST_HISTORY_DAYS = 90

# API field -> (our column, accepted JSON types, expected unit)
HOURLY_FIELDS: dict[str, tuple[str, tuple[type, ...], str]] = {
    "temperature_2m": ("temperature_c", (int, float), "°C"),
    "relative_humidity_2m": ("humidity_pct", (int,), "%"),
    "precipitation": ("precipitation_mm", (int, float), "mm"),
    "wind_speed_10m": ("wind_speed_kmh", (int, float), "km/h"),
    "wind_direction_10m": ("wind_direction", (int,), "°"),
    "weather_code": ("weather_code", (int,), "wmo code"),
}


class SchemaChangeError(Exception):
    """The API response no longer matches what the warehouse tables expect."""


def base_url_for(target_date: str) -> str:
    oldest = datetime.now(UTC).date() - timedelta(days=FORECAST_HISTORY_DAYS)
    return HISTORICAL_URL if date.fromisoformat(target_date) < oldest else FORECAST_URL


def build_session() -> requests.Session:
    retry = Retry(total=4, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504))
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def fetch(session: requests.Session, lat: float, lon: float, target_date: str) -> bytes:
    """Return the response body untouched, so it can be archived before parsing."""
    response = session.get(
        base_url_for(target_date),
        params={
            "latitude": str(lat),
            "longitude": str(lon),
            "hourly": ",".join(HOURLY_FIELDS),
            "start_date": target_date,
            "end_date": target_date,
            "timezone": "UTC",
        },
        timeout=30,
    )
    response.raise_for_status()
    return response.content


def parse(body: bytes, city: str, lat: float, lon: float, target_date: str) -> list[dict]:
    """Validate the response, then turn its one-list-per-variable layout into hourly rows."""
    payload = json.loads(body)
    hourly = payload.get("hourly") if isinstance(payload, dict) else None
    units = payload.get("hourly_units") if isinstance(payload, dict) else None
    if not isinstance(hourly, dict) or not isinstance(units, dict):
        raise SchemaChangeError("response has no 'hourly' / 'hourly_units' objects")
    validate(hourly, units, target_date)

    return [
        {
            "city": city,
            "latitude": lat,
            "longitude": lon,
            "timestamp_utc": datetime.fromisoformat(timestamp),
            **{column: hourly[field][i] for field, (column, _, _) in HOURLY_FIELDS.items()},
        }
        for i, timestamp in enumerate(hourly["time"])
    ]


def validate(hourly: dict, units: dict, target_date: str) -> None:
    """Missing, retyped or re-united fields fail the load. Extra fields are only logged."""
    problems = []

    expected_times = [f"{target_date}T{hour:02d}:00" for hour in range(24)]
    if hourly.get("time") != expected_times:
        problems.append(f"'time' is not the 24 hours of {target_date}")

    for field, (_, types, unit) in HOURLY_FIELDS.items():
        values = hourly.get(field)
        if not isinstance(values, list):
            problems.append(f"'{field}' is missing or not a list")
            continue
        if len(values) != len(expected_times):
            problems.append(f"'{field}' has {len(values)} values, expected 24")
        # type() rather than isinstance(): bool is a subclass of int.
        bad = {type(v).__name__ for v in values if v is not None and type(v) not in types}
        if bad:
            problems.append(f"'{field}' has unexpected type(s): {', '.join(sorted(bad))}")
        if units.get(field) != unit:
            problems.append(f"'{field}' unit is {units.get(field)!r}, expected {unit!r}")

    unexpected = sorted(set(hourly) - set(HOURLY_FIELDS) - {"time"})
    if unexpected:
        logger.warning("API returned new field(s), ignored: %s", ", ".join(unexpected))

    if problems:
        raise SchemaChangeError("; ".join(problems))
