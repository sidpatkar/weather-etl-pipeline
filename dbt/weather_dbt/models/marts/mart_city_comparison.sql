select
    city,

    count(*)                                             as total_days,
    {{ avg_1dp('avg_temperature_celsius') }}             as overall_avg_temp_celsius,
    min(min_temperature_celsius)                          as record_low_celsius,
    max(max_temperature_celsius)                          as record_high_celsius,

    {{ avg_1dp('total_precipitation_mm') }}              as avg_daily_precipitation_mm,
    round(sum(total_precipitation_mm), 1)                as total_precipitation_mm,
    round(
        100.0 * count(*) filter (where total_precipitation_mm > 0) / count(*), 1
    ) as rainy_day_percentage,

    {{ avg_1dp('avg_wind_speed_kmh') }}                  as overall_avg_wind_kmh,
    max(max_wind_speed_kmh)                               as record_wind_gust_kmh,

    min(weather_date) as data_from,
    max(weather_date) as data_until

from {{ ref('int_daily_weather') }}

group by city
order by overall_avg_temp_celsius desc
