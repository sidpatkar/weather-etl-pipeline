select
    city,
    date_trunc('day', observed_at)::date    as weather_date,

    round(avg(temperature_celsius)::numeric, 1)     as avg_temperature_celsius,
    min(temperature_celsius)                         as min_temperature_celsius,
    max(temperature_celsius)                         as max_temperature_celsius,
    round(avg(relative_humidity)::numeric, 1)        as avg_humidity_pct,
    round(sum(precipitation_mm)::numeric, 1)         as total_precipitation_mm,
    round(avg(wind_speed_kmh)::numeric, 1)           as avg_wind_speed_kmh,
    max(wind_speed_kmh)                              as max_wind_speed_kmh,
    count(*)                                         as observation_count

from {{ ref('stg_weather') }}

group by city, date_trunc('day', observed_at)::date
