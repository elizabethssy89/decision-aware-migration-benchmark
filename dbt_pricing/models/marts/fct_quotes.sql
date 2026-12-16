-- Final monthly quote and pricing decisions per service (spec steps 10-14, section 5).
with priced as (
    select
        c.service_id,
        c.rate_per_ton,
        c.disposal_cost,
        c.haul_cost,
        c.rental_cost,
        c.min_monthly_charge,
        c.disposal_cost + c.haul_cost + c.rental_cost as base_cost,
        (c.disposal_cost + c.haul_cost + c.rental_cost)
            * (1 + c.margin_pct)
            * (1 - coalesce(c.discount_pct, 0)) as discounted_price,
        f.fuel_steps,
        f.fuel_step_pct
    from {{ ref('int_service_costs') }} c
    join {{ ref('int_fuel_surcharge') }} f on f.service_id = c.service_id
),

finalized as (
    select
        *,
        discounted_price * fuel_steps * fuel_step_pct as fuel_amount,
        {{ round_half_up('discounted_price + discounted_price * fuel_steps * fuel_step_pct') }}
            as rounded_subtotal
    from priced
)

select
    f.service_id,
    case when f.rate_per_ton is null then 'UNPRICEABLE' else 'PRICED' end as quote_status,
    case when f.rate_per_ton is not null then {{ round_half_up('f.disposal_cost') }} end
        as disposal_cost,
    case when f.rate_per_ton is not null then {{ round_half_up('f.haul_cost') }} end
        as haul_cost,
    case when f.rate_per_ton is not null then {{ round_half_up('f.rental_cost') }} end
        as rental_cost,
    case when f.rate_per_ton is not null then {{ round_half_up('f.fuel_amount') }} end
        as fuel_amount,
    case when f.rate_per_ton is not null then f.fuel_steps end as fuel_steps,
    case when f.rate_per_ton is not null
        then greatest(f.rounded_subtotal, f.min_monthly_charge) end as final_price,
    case when f.rate_per_ton is not null
        then f.rounded_subtotal < f.min_monthly_charge end as min_charge_applied,
    case when f.rate_per_ton is not null
        then (f.discounted_price - f.base_cost) / f.discounted_price < k.approval_margin_floor
            or greatest(f.rounded_subtotal, f.min_monthly_charge) >= k.large_account_threshold
    end as requires_approval
from finalized f
cross join {{ ref('stg_pricing_constants') }} k
