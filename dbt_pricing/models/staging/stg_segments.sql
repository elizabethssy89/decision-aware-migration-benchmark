select segment, cast(margin_pct as double) as margin_pct
from {{ source('raw', 'segments') }}
