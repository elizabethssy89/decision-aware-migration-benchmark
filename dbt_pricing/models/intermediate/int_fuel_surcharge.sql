-- Fuel surcharge steps for each service's region and quote week (spec step 12).
-- Steps are computed in integer thousandths of a dollar so 3.800 gives exactly 8.
select
    x.service_id,
    f.price_per_gal as fuel_price,
    greatest(
        0,
        (cast(round(f.price_per_gal * 1000) as integer)
            - cast(round(k.fuel_base_price * 1000) as integer))
        // cast(round(k.fuel_step * 1000) as integer)
    ) as fuel_steps,
    k.fuel_step_pct
from {{ ref('int_service_context') }} x
cross join {{ ref('stg_pricing_constants') }} k
left join {{ ref('stg_fuel_index') }} f
    on f.region = x.region
    and f.week_start <= x.quote_date
    and x.quote_date < f.week_start + interval 7 day
