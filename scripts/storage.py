"""Where data lands: PostgreSQL in local mode, S3 (queried by Athena) in AWS mode.

Both classes offer the same three methods, so the ingestion code does not care which
one it is given.
"""

import io
import os
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from typing import Any, Protocol
from uuid import uuid4

HOURLY_COLUMNS = [
    "city", "latitude", "longitude", "timestamp_utc", "temperature_c", "humidity_pct",
    "precipitation_mm", "wind_speed_kmh", "wind_direction", "weather_code",
]  # fmt: skip


@dataclass
class RunRecord:
    """One attempt to load one city-day."""

    run_id: str
    logical_date: date
    city: str
    status: str
    rows_extracted: int
    rows_loaded: int
    started_at: datetime
    duration_seconds: float
    error: str | None


class Storage(Protocol):
    def save_raw(self, city: str, day: str, body: bytes) -> None: ...
    def load_hourly(self, city: str, day: str, rows: list[dict]) -> int: ...
    def record_run(self, run: RunRecord) -> None: ...


class PostgresStorage:
    def _connect(self):
        import psycopg2

        return psycopg2.connect(
            host=os.getenv("WAREHOUSE_HOST", "localhost"),
            port=os.getenv("WAREHOUSE_PORT", "5432"),
            dbname=os.getenv("WAREHOUSE_DB", "weather_warehouse"),
            user=os.getenv("WAREHOUSE_USER", "warehouse"),
            password=os.getenv("WAREHOUSE_PASSWORD", "warehouse"),
        )

    def _insert(self, sql: str, values: list[tuple]) -> int:
        from psycopg2.extras import execute_values

        conn = self._connect()
        try:
            with conn, conn.cursor() as cur:  # commits, or rolls back on error
                execute_values(cur, sql, values)
                return cur.rowcount
        finally:
            conn.close()

    def save_raw(self, city: str, day: str, body: bytes) -> None:
        """Local mode keeps no raw archive; the API can simply be asked again."""

    def load_hourly(self, city: str, day: str, rows: list[dict]) -> int:
        updates = ", ".join(
            f"{c} = EXCLUDED.{c}" for c in HOURLY_COLUMNS if c not in ("city", "timestamp_utc")
        )
        return self._insert(
            f"""
            INSERT INTO raw.weather_hourly ({", ".join(HOURLY_COLUMNS)}) VALUES %s
            ON CONFLICT (city, timestamp_utc) DO UPDATE SET {updates}, ingested_at = NOW()
            """,
            [tuple(row[c] for c in HOURLY_COLUMNS) for row in rows],
        )

    def record_run(self, run: RunRecord) -> None:
        record = asdict(run)
        self._insert(
            f"INSERT INTO raw.pipeline_runs ({', '.join(record)}) VALUES %s",
            [tuple(record.values())],
        )


class S3Storage:
    """Every key is derived from the city and day, so loading a day again overwrites it."""

    def __init__(self, bucket: str, client: Any = None):
        import boto3

        self.bucket = bucket
        self.client = client or boto3.client("s3")

    def save_raw(self, city: str, day: str, body: bytes) -> None:
        self.client.put_object(
            Bucket=self.bucket,
            Key=f"raw/date={day}/city={slug(city)}/response.json",
            Body=body,
            ContentType="application/json",
        )

    def load_hourly(self, city: str, day: str, rows: list[dict]) -> int:
        import pyarrow as pa

        schema = pa.schema(
            [
                ("city", pa.string()),
                ("latitude", pa.float64()),
                ("longitude", pa.float64()),
                ("timestamp_utc", pa.timestamp("ms")),
                ("temperature_c", pa.float64()),
                ("humidity_pct", pa.int32()),
                ("precipitation_mm", pa.float64()),
                ("wind_speed_kmh", pa.float64()),
                ("wind_direction", pa.int32()),
                ("weather_code", pa.int32()),
                ("ingested_at", pa.timestamp("ms")),
            ]
        )
        now = utc_now()
        self._put_parquet(
            f"hourly/observation_date={day}/{slug(city)}.parquet",
            [{**row, "ingested_at": now} for row in rows],
            schema,
        )
        return len(rows)

    def record_run(self, run: RunRecord) -> None:
        import pyarrow as pa

        schema = pa.schema(
            [
                ("run_id", pa.string()),
                ("city", pa.string()),
                ("status", pa.string()),
                ("rows_extracted", pa.int32()),
                ("rows_loaded", pa.int32()),
                ("started_at", pa.timestamp("ms")),
                ("duration_seconds", pa.float64()),
                ("error", pa.string()),
            ]
        )
        record = asdict(run)
        day = record.pop("logical_date")  # a partition column: lives in the path, not the file
        # A fresh name each time: attempts are a history, so they must never overwrite.
        key = f"pipeline_runs/logical_date={day}/{slug(run.city)}-{uuid4().hex}.parquet"
        self._put_parquet(key, [record], schema)

    def _put_parquet(self, key: str, rows: list[dict], schema: Any) -> None:
        import pyarrow as pa
        import pyarrow.parquet as pq

        buffer = io.BytesIO()
        pq.write_table(pa.Table.from_pylist(rows, schema=schema), buffer)
        self.client.put_object(Bucket=self.bucket, Key=key, Body=buffer.getvalue())


def slug(city: str) -> str:
    return city.lower().replace(" ", "-")


def utc_now() -> datetime:
    """Naive UTC, matching the TIMESTAMP columns in both warehouses."""
    return datetime.now(UTC).replace(tzinfo=None)


def get_storage() -> Storage:
    target = os.getenv("PIPELINE_TARGET", "local")
    if target == "local":
        return PostgresStorage()
    if target == "aws":
        return S3Storage(os.environ["WEATHER_BUCKET"])
    raise ValueError(f"PIPELINE_TARGET must be 'local' or 'aws', got {target!r}")
