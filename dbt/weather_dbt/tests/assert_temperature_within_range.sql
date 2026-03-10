-- Fails if any temperature falls outside a realistic range for the Netherlands
select
    weather_id,
    city,
    observed_at,
    temperature_celsius
from {{ ref('stg_weather') }}
where temperature_celsius < -40
   or temperature_celsius > 50
