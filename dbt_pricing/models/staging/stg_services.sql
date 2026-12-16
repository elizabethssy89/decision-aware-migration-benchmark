select
    service_id,
    customer_id,
    container_code,
    material,
    cast(quantity as integer) as quantity,
    cast(pickups_per_week as integer) as pickups_per_week,
    cast(discount_pct as double) as discount_pct,
    cast(quote_date as date) as quote_date
from {{ source('raw', 'services') }}
