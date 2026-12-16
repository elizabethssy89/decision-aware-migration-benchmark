-- One row per service with customer, market, container, material and segment attributes.
select
    s.service_id,
    s.quote_date,
    s.material,
    s.quantity,
    s.pickups_per_week,
    s.discount_pct,
    c.segment,
    m.market_id,
    m.region,
    m.disposal_site_id,
    m.labor_rate_per_hour,
    m.min_monthly_charge,
    k.volume_value,
    k.volume_unit,
    k.minutes_per_lift,
    k.monthly_rental,
    mat.density_lb_per_yd3,
    seg.margin_pct
from {{ ref('stg_services') }} s
join {{ ref('stg_customers') }} c on c.customer_id = s.customer_id
join {{ ref('stg_markets') }} m on m.market_id = c.market_id
join {{ ref('stg_containers') }} k on k.container_code = s.container_code
join {{ ref('stg_materials') }} mat on mat.material = s.material
join {{ ref('stg_segments') }} seg on seg.segment = c.segment
