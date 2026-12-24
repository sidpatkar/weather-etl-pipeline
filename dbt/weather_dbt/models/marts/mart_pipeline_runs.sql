-- One row per loaded date: did it work, how often was it tried, what did it load?
with attempts as (
    select
        *,
        row_number() over (partition by logical_date, city order by started_at desc) as recency
    from {{ source('raw', 'pipeline_runs') }}
)

select
    logical_date,

    case
        when count(*) filter (where recency = 1 and status = 'failed') > 0 then 'failed'
        else 'success'
    end                                                          as latest_status,
    count(*) filter (where recency = 1 and status = 'success')   as cities_loaded,
    sum(case when recency = 1 then rows_loaded else 0 end)       as rows_loaded,

    count(*)                                                     as attempts,
    count(*) filter (where status = 'failed')                    as failed_attempts,
    round(100.0 * count(*) filter (where status = 'failed') / count(*), 1) as failure_rate_pct,
    sum(duration_seconds)                                        as total_duration_seconds,
    max(started_at)                                              as last_attempt_at

from attempts

group by logical_date
