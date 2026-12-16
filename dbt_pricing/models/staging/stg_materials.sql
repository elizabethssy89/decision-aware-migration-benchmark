select material, cast(density_lb_per_yd3 as double) as density_lb_per_yd3
from {{ source('raw', 'materials') }}
