select
    -- Built from the natural key, so a row keeps its id when it is reloaded.
    city || '_' || cast(timestamp_utc as varchar)   as weather_id,
    city,
    latitude,
    longitude,
    timestamp_utc                                   as observed_at,
    {% if target.type == 'athena' -%}
    observation_date,  -- the S3 partition: filtering on it limits what Athena scans
    {%- else -%}
    cast(timestamp_utc as date)                     as observation_date,
    {%- endif %}
    cast(temperature_c as decimal(5, 2))            as temperature_celsius,
    humidity_pct                                    as relative_humidity,
    cast(precipitation_mm as decimal(6, 2))         as precipitation_mm,
    cast(wind_speed_kmh as decimal(6, 2))           as wind_speed_kmh,
    wind_direction                                  as wind_direction_degrees,
    weather_code,
    ingested_at

from {{ source('raw', 'weather_hourly') }}

where temperature_c is not null
