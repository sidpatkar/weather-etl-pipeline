{# table_type only matters on Athena: merge needs Iceberg, plain Parquet has no row updates. #}
{{ config(
    materialized='incremental',
    unique_key=['city', 'weather_date'],
    incremental_strategy='merge' if target.type == 'athena' else 'delete+insert',
    table_type='iceberg'
) }}

select
    city,
    observation_date                                 as weather_date,

    {{ avg_1dp('temperature_celsius') }}             as avg_temperature_celsius,
    min(temperature_celsius)                         as min_temperature_celsius,
    max(temperature_celsius)                         as max_temperature_celsius,
    {{ avg_1dp('relative_humidity') }}               as avg_humidity_pct,
    round(sum(precipitation_mm), 1)                  as total_precipitation_mm,
    {{ avg_1dp('wind_speed_kmh') }}                  as avg_wind_speed_kmh,
    max(wind_speed_kmh)                              as max_wind_speed_kmh,
    count(*)                                         as observation_count

from {{ ref('stg_weather') }}
{{ load_window('observation_date') }}

group by city, observation_date
