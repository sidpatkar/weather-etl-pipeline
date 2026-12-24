{# Limits an incremental run to the dates being loaded, passed as
   --vars '{"start_date": "2026-12-01", "end_date": "2026-12-01"}'.
   Without vars, or on the first build, every date is processed. #}
{% macro load_window(column) -%}
    {%- if is_incremental() and var('start_date', none) %}
where {{ column }} between date '{{ var("start_date") }}' and date '{{ var("end_date") }}'
    {%- endif %}
{%- endmacro %}
