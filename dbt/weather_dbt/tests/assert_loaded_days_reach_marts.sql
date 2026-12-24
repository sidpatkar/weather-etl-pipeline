-- Fails if a city-day was loaded successfully but is missing from the daily mart,
-- for example because an incremental run was given the wrong dates
select distinct runs.logical_date, runs.city
from {{ source('raw', 'pipeline_runs') }} as runs
left join {{ ref('mart_daily_summary') }} as daily
    on daily.city = runs.city
    and daily.weather_date = runs.logical_date
where runs.status = 'success'
  and daily.city is null
