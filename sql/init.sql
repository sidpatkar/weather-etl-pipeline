CREATE USER warehouse WITH PASSWORD 'warehouse';
CREATE DATABASE weather_warehouse OWNER warehouse;

\connect weather_warehouse

CREATE SCHEMA IF NOT EXISTS raw AUTHORIZATION warehouse;
GRANT ALL PRIVILEGES ON SCHEMA raw TO warehouse;
GRANT ALL PRIVILEGES ON SCHEMA public TO warehouse;

SET ROLE warehouse;

CREATE TABLE raw.weather_hourly (
    id              SERIAL PRIMARY KEY,
    city            VARCHAR(50)   NOT NULL,
    latitude        DECIMAL(8,4)  NOT NULL,
    longitude       DECIMAL(8,4)  NOT NULL,
    timestamp_utc   TIMESTAMP     NOT NULL,
    temperature_c   DECIMAL(5,2),
    humidity_pct    INTEGER,
    precipitation_mm DECIMAL(6,2),
    wind_speed_kmh  DECIMAL(6,2),
    wind_direction  INTEGER,
    weather_code    INTEGER,
    ingested_at     TIMESTAMP     DEFAULT NOW(),

    CONSTRAINT uq_city_timestamp UNIQUE (city, timestamp_utc)
);

CREATE INDEX idx_weather_city ON raw.weather_hourly (city);
CREATE INDEX idx_weather_timestamp ON raw.weather_hourly (timestamp_utc);
CREATE INDEX idx_weather_ingested ON raw.weather_hourly (ingested_at);


-- One row per attempt to load one city-day, failed attempts included.
CREATE TABLE raw.pipeline_runs (
    run_id           TEXT          NOT NULL,
    logical_date     DATE          NOT NULL,
    city             VARCHAR(50)   NOT NULL,
    status           VARCHAR(10)   NOT NULL,
    rows_extracted   INTEGER       NOT NULL,
    rows_loaded      INTEGER       NOT NULL,
    started_at       TIMESTAMP     NOT NULL,
    duration_seconds DOUBLE PRECISION NOT NULL,
    error            TEXT
);
