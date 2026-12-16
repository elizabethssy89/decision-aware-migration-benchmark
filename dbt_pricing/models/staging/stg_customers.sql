select customer_id, market_id, segment
from {{ source('raw', 'customers') }}
