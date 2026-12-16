select
    disposal_site_id,
    material,
    cast(rate_per_ton as double) as rate_per_ton,
    cast(effective_from as date) as effective_from,
    cast(effective_to as date) as effective_to
from {{ source('raw', 'disposal_rates') }}
