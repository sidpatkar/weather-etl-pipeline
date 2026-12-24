-- Two made-up days for all five cities, so CI can build and test the dbt models
-- without calling the weather API. Never load this into a real warehouse.
INSERT INTO raw.weather_hourly (
    city, latitude, longitude, timestamp_utc, temperature_c, humidity_pct,
    precipitation_mm, wind_speed_kmh, wind_direction, weather_code
)
SELECT
    city, 52.0, 5.0, ts,
    5 + extract(hour FROM ts) / 4, 80, 0.1, 15, 200, 3
FROM unnest(ARRAY['Amsterdam', 'Rotterdam', 'The Hague', 'Utrecht', 'Eindhoven']) AS city
CROSS JOIN generate_series(
    timestamp '2026-12-01 00:00', timestamp '2026-12-02 23:00', interval '1 hour'
) AS ts;

INSERT INTO raw.pipeline_runs
SELECT 'ci', day, city, 'success', 24, 24, now(), 0.5, NULL
FROM unnest(ARRAY['Amsterdam', 'Rotterdam', 'The Hague', 'Utrecht', 'Eindhoven']) AS city
CROSS JOIN unnest(ARRAY[date '2026-12-01', date '2026-12-02']) AS day;
