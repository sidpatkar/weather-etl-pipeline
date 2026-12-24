from datetime import date

import pytest

from scripts import ingest_weather, open_meteo
from tests.test_open_meteo import DAY, payload


class MemoryStorage:
    def __init__(self):
        self.raw, self.hourly, self.runs = {}, {}, []

    def save_raw(self, city, day, body):
        self.raw[city, day] = body

    def load_hourly(self, city, day, rows):
        self.hourly[city, day] = rows
        return len(rows)

    def record_run(self, run):
        self.runs.append(run)


@pytest.fixture
def api(monkeypatch):
    """Fake API. Put a body or an exception in the dict to override one latitude."""
    import json

    overrides = {}

    def fake_fetch(session, lat, lon, target_date):
        answer = overrides.get(lat, payload())
        if isinstance(answer, Exception):
            raise answer
        return json.dumps(answer).encode()

    monkeypatch.setattr(open_meteo, "fetch", fake_fetch)
    return overrides


def test_run_loads_every_city_and_records_it(api):
    storage = MemoryStorage()
    assert ingest_weather.run(DAY, "run-1", storage) == 5 * 24
    assert {r.city for r in storage.runs} == set(ingest_weather.CITIES)
    assert all((r.status, r.rows_extracted, r.rows_loaded) == ("success", 24, 24)
               for r in storage.runs)  # fmt: skip
    assert storage.runs[0].logical_date == date(2026, 12, 23)


def test_one_failing_city_still_loads_the_rest_but_fails_the_run(api):
    storage = MemoryStorage()
    api[ingest_weather.CITIES["Utrecht"]["lat"]] = ConnectionError("no route")
    with pytest.raises(RuntimeError, match="Utrecht.*no route"):
        ingest_weather.run(DAY, "run-1", storage)
    assert len(storage.hourly) == 4
    failed = [r for r in storage.runs if r.status == "failed"]
    assert [(r.city, r.rows_loaded) for r in failed] == [("Utrecht", 0)]


def test_schema_change_keeps_the_raw_response_but_loads_nothing(api):
    storage = MemoryStorage()
    broken = payload()
    del broken["hourly"]["precipitation"]
    api[ingest_weather.CITIES["Utrecht"]["lat"]] = broken
    with pytest.raises(RuntimeError, match="SchemaChangeError.*precipitation"):
        ingest_weather.run(DAY, "run-1", storage)
    assert ("Utrecht", DAY) in storage.raw
    assert ("Utrecht", DAY) not in storage.hourly
