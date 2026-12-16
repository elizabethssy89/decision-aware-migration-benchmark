select
    region,
    cast(week_start as date) as week_start,
    cast(price_per_gal as decimal(6, 3)) as price_per_gal
from {{ source('raw', 'fuel_index') }}
