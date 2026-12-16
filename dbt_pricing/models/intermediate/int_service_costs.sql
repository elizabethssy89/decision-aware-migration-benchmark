-- Volume, lifts, tons and monthly cost components (spec steps 2-9). Unrounded.
with ctx as (
    select
        x.*,
        case when x.volume_unit = 'gal' then x.volume_value / k.gal_per_yd3
             else x.volume_value end as volume_yd3,
        x.quantity * x.pickups_per_week * 52.0 / 12.0 as monthly_lifts,
        k.fill_factor
    from {{ ref('int_service_context') }} x
    cross join {{ ref('stg_pricing_constants') }} k
),

rated as (
    select
        ctx.*,
        r.rate_per_ton
    from ctx
    left join {{ ref('stg_disposal_rates') }} r
        on r.disposal_site_id = ctx.disposal_site_id
        and r.material = ctx.material
        and r.effective_from <= ctx.quote_date
        and (r.effective_to is null or ctx.quote_date < r.effective_to)
)

select
    *,
    volume_yd3 * fill_factor * density_lb_per_yd3 * monthly_lifts / 2000.0 as monthly_tons,
    volume_yd3 * fill_factor * density_lb_per_yd3 * monthly_lifts / 2000.0
        * rate_per_ton as disposal_cost,
    monthly_lifts * minutes_per_lift / 60.0 * labor_rate_per_hour as haul_cost,
    quantity * monthly_rental as rental_cost
from rated
