select
    cast(gal_per_yd3 as double) as gal_per_yd3,
    cast(fill_factor as double) as fill_factor,
    cast(fuel_base_price as decimal(6, 3)) as fuel_base_price,
    cast(fuel_step as decimal(6, 3)) as fuel_step,
    cast(fuel_step_pct as double) as fuel_step_pct,
    cast(approval_margin_floor as double) as approval_margin_floor,
    cast(large_account_threshold as double) as large_account_threshold
from {{ source('raw', 'pricing_constants') }}
