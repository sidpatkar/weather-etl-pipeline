import io
from datetime import date, datetime

import pyarrow.parquet as pq
import pytest

from scripts import open_meteo, storage
from tests.test_open_meteo import DAY, payload


class FakeS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body, **_):
        self.objects[Key] = Body


@pytest.fixture
def s3():
    return storage.S3Storage("bucket", client=FakeS3())


def hourly_rows():
    import json

    return open_meteo.parse(json.dumps(payload()).encode(), "The Hague", 52.0705, 4.3007, DAY)


def test_raw_response_is_stored_byte_for_byte(s3):
    s3.save_raw("The Hague", DAY, b'{"a": 1}')
    assert s3.client.objects == {f"raw/date={DAY}/city=the-hague/response.json": b'{"a": 1}'}


def test_loading_a_day_twice_leaves_one_file(s3):
    assert s3.load_hourly("The Hague", DAY, hourly_rows()) == 24
    s3.load_hourly("The Hague", DAY, hourly_rows())
    ((key, body),) = s3.client.objects.items()
    assert key == f"hourly/observation_date={DAY}/the-hague.parquet"
    table = pq.ParquetFile(io.BytesIO(body)).read()
    assert table.num_rows == 24
    assert table.column_names == [*storage.HOURLY_COLUMNS, "ingested_at"]


def test_every_attempt_keeps_its_own_run_record(s3):
    run = storage.RunRecord(
        "run-1", date(2026, 12, 23), "Utrecht", "failed", 0, 0, datetime(2026, 12, 24), 1.5, "boom"
    )
    s3.record_run(run)
    s3.record_run(run)
    assert len(s3.client.objects) == 2
    body = next(iter(s3.client.objects.values()))
    (row,) = pq.ParquetFile(io.BytesIO(body)).read().to_pylist()
    assert (row["status"], row["error"]) == ("failed", "boom")
    assert "logical_date" not in row


def test_unknown_target_is_rejected(monkeypatch):
    monkeypatch.setenv("PIPELINE_TARGET", "azure")
    with pytest.raises(ValueError, match="azure"):
        storage.get_storage()
