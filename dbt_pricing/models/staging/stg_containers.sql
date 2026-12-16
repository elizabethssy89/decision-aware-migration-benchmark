select
    container_code,
    container_class,
    cast(volume_value as double) as volume_value,
    volume_unit,
    cast(minutes_per_lift as double) as minutes_per_lift,
    cast(monthly_rental as double) as monthly_rental
from {{ source('raw', 'containers') }}
