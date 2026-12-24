import json
import logging
from datetime import UTC, datetime, timedelta

import pytest

from scripts import open_meteo
from scripts.open_meteo import SchemaChangeError

DAY = "2026-12-23"


def payload() -> dict:
    return {
        "latitude": 52.366,
        "hourly_units": {"time": "iso8601"}
        | {field: unit for field, (_, _, unit) in open_meteo.HOURLY_FIELDS.items()},
        "hourly": {
            "time": [f"{DAY}T{h:02d}:00" for h in range(24)],
            "temperature_2m": [7.5] * 24,
            "relative_humidity_2m": [89] * 24,
            "precipitation": [0.1] * 24,
            "wind_speed_10m": [9] * 24,
            "wind_direction_10m": [262] * 24,
            "weather_code": [3] * 24,
        },
    }


def parse(body: dict) -> list[dict]:
    return open_meteo.parse(json.dumps(body).encode(), "Amsterdam", 52.3676, 4.9041, DAY)


def test_parse_returns_one_row_per_hour():
    rows = parse(payload())
    assert len(rows) == 24
    assert rows[23] == {
        "city": "Amsterdam",
        "latitude": 52.3676,
        "longitude": 4.9041,
        "timestamp_utc": datetime(2026, 12, 23, 23),
        "temperature_c": 7.5,
        "humidity_pct": 89,
        "precipitation_mm": 0.1,
        "wind_speed_kmh": 9,
        "wind_direction": 262,
        "weather_code": 3,
    }


def test_null_measurements_are_allowed():
    body = payload()
    body["hourly"]["temperature_2m"][0] = None
    assert parse(body)[0]["temperature_c"] is None


def test_renamed_field_fails_and_names_the_field():
    body = payload()
    body["hourly"]["temperature"] = body["hourly"].pop("temperature_2m")
    with pytest.raises(SchemaChangeError, match="'temperature_2m' is missing"):
        parse(body)


def test_changed_type_fails():
    body = payload()
    body["hourly"]["weather_code"] = ["3"] * 24
    with pytest.raises(SchemaChangeError, match="unexpected type.*str"):
        parse(body)


def test_changed_unit_fails():
    body = payload()
    body["hourly_units"]["temperature_2m"] = "°F"
    with pytest.raises(SchemaChangeError, match="unit is '°F'"):
        parse(body)


def test_short_day_fails():
    body = payload()
    body["hourly"] = {field: values[:20] for field, values in body["hourly"].items()}
    with pytest.raises(SchemaChangeError, match="24 hours"):
        parse(body)


def test_missing_hourly_block_fails():
    with pytest.raises(SchemaChangeError):
        parse({"error": True})


def test_new_field_is_logged_not_fatal(caplog):
    body = payload()
    body["hourly"]["snowfall"] = [0] * 24
    with caplog.at_level(logging.WARNING):
        assert len(parse(body)) == 24
    assert "snowfall" in caplog.text


@pytest.mark.parametrize(
    ("days_ago", "url"), [(1, open_meteo.FORECAST_URL), (200, open_meteo.HISTORICAL_URL)]
)
def test_old_dates_use_the_historical_api(days_ago, url):
    day = datetime.now(UTC).date() - timedelta(days=days_ago)
    assert open_meteo.base_url_for(day.isoformat()) == url
