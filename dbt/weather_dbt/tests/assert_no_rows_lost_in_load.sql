-- Fails if a successful load wrote a different number of rows than the API returned
select run_id, logical_date, city, rows_extracted, rows_loaded
from {{ source('raw', 'pipeline_runs') }}
where status = 'success'
  and rows_loaded <> rows_extracted
