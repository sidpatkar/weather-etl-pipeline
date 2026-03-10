select
    city,

    count(*)                                             as total_days,
    round(avg(avg_temperature_celsius)::numeric, 1)      as overall_avg_temp_celsius,
    min(min_temperature_celsius)                          as record_low_celsius,
    max(max_temperature_celsius)                          as record_high_celsius,

    round(avg(total_precipitation_mm)::numeric, 1)        as avg_daily_precipitation_mm,
    round(sum(total_precipitation_mm)::numeric, 1)        as total_precipitation_mm,
    round(
        100.0 * count(*) filter (where total_precipitation_mm > 0) / count(*), 1
    ) as rainy_day_percentage,

    round(avg(avg_wind_speed_kmh)::numeric, 1)            as overall_avg_wind_kmh,
    max(max_wind_speed_kmh)                               as record_wind_gust_kmh,

    min(weather_date) as data_from,
    max(weather_date) as data_until

from {{ ref('int_daily_weather') }}

group by city
order by overall_avg_temp_celsius desc
