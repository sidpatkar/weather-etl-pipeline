{# table_type only matters on Athena: merge needs Iceberg, plain Parquet has no row updates. #}
{{ config(
    materialized='incremental',
    unique_key=['city', 'weather_date'],
    incremental_strategy='merge' if target.type == 'athena' else 'delete+insert',
    table_type='iceberg'
) }}

select
    city,
    weather_date,

    avg_temperature_celsius,
    min_temperature_celsius,
    max_temperature_celsius,
    round(max_temperature_celsius - min_temperature_celsius, 1) as temperature_range_celsius,

    avg_humidity_pct,
    total_precipitation_mm,
    total_precipitation_mm > 0 as is_rainy_day,

    avg_wind_speed_kmh,
    max_wind_speed_kmh,
    case
        when avg_wind_speed_kmh < 6   then 'Calm'
        when avg_wind_speed_kmh < 20  then 'Light breeze'
        when avg_wind_speed_kmh < 40  then 'Moderate wind'
        when avg_wind_speed_kmh < 62  then 'Strong wind'
        else 'Storm'
    end as wind_description,

    observation_count,
    case
        when observation_count = 24 then 'Complete'
        when observation_count >= 18 then 'Mostly complete'
        else 'Incomplete'
    end as data_quality

from {{ ref('int_daily_weather') }}
{{ load_window('weather_date') }}
