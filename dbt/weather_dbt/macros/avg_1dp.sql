{# Average rounded to one decimal. The cast fixes the scale first, because Athena's
   avg() keeps the input's scale while Postgres widens it. #}
{% macro avg_1dp(column) -%}
    round(avg(cast({{ column }} as decimal(12, 6))), 1)
{%- endmacro %}
