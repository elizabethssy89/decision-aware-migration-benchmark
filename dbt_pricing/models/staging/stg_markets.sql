select
    market_id,
    region,
    disposal_site_id,
    cast(labor_rate_per_hour as double) as labor_rate_per_hour,
    cast(min_monthly_charge as double) as min_monthly_charge
from {{ source('raw', 'markets') }}
