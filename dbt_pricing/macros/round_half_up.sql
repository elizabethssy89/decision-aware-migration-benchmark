{# Round a non-negative money amount to cents, ties away from zero.
   The 1e-7 nudge absorbs binary-float error at exact half-cent ties. #}
{% macro round_half_up(x) -%}
    (floor(({{ x }}) * 100 + 0.5 + 1e-7) / 100)
{%- endmacro %}
