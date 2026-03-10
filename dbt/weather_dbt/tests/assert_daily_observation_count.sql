-- Fails if any city-day combination has fewer than 12 hourly observations
select
    city,
    weather_date,
    observation_count
from {{ ref('int_daily_weather') }}
where observation_count < 12
