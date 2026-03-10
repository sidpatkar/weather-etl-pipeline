select
    id                          as weather_id,
    city,
    latitude,
    longitude,
    timestamp_utc::timestamp    as observed_at,
    temperature_c               as temperature_celsius,
    humidity_pct                as relative_humidity,
    precipitation_mm,
    wind_speed_kmh,
    wind_direction              as wind_direction_degrees,
    weather_code,
    ingested_at

from {{ source('raw', 'weather_hourly') }}

where temperature_c is not null
