# Pricing Rule Specification (v1.0)

This document is the **independent rule definition**. It is the ground truth for
*rule correctness*. It is written separately from every implementation; the
reference oracle (`src/pdv/reference.py`) transcribes it line by line.

The domain is a generic **recurring container service** (commercial collection of
waste, recycling, organics or construction debris). All customers, markets and
service configurations are synthetic. Cost inputs are transparent parameters (see
`params/cost_inputs.yaml`); nothing is taken from any company's pricing system.

## 1. Inputs

| Table | Grain | Key fields |
|---|---|---|
| `services` | one priced service line | `service_id`, `customer_id`, `container_code`, `material`, `quantity`, `pickups_per_week`, `discount_pct` (nullable), `quote_date` |
| `customers` | customer | `customer_id`, `market_id`, `segment` |
| `markets` | market | `market_id`, `region`, `disposal_site_id`, `labor_rate_per_hour`, `min_monthly_charge` |
| `containers` | container type | `container_code`, `container_class`, `volume_value`, `volume_unit` (`gal` or `yd3`), `minutes_per_lift`, `monthly_rental` |
| `materials` | material | `material`, `density_lb_per_yd3` |
| `segments` | customer segment | `segment`, `margin_pct` |
| `disposal_rates` | site × material × validity period | `disposal_site_id`, `material`, `rate_per_ton`, `effective_from`, `effective_to` (exclusive, nullable = open) |
| `fuel_index` | region × week | `region`, `week_start` (Monday), `price_per_gal` (3 decimals) |
| `pricing_constants` | single row | see §2 |

## 2. Constants

| Name | Value | Meaning |
|---|---|---|
| `gal_per_yd3` | 201.974 | US gallons in one cubic yard |
| `fill_factor` | 0.75 | average container fill at pickup |
| `weeks_per_year` / `months_per_year` | 52 / 12 | recurring-lift conversion |
| `fuel_base_price` | 3.000 | $/gal at which surcharge is zero |
| `fuel_step` | 0.100 | $/gal per surcharge step |
| `fuel_step_pct` | 0.005 | surcharge per full step (0.5%) |
| `approval_margin_floor` | 0.10 | contribution margin below which approval is needed |
| `large_account_threshold` | 5000.00 | final monthly price at or above which approval is needed |

## 3. Calculation (per service, monthly)

All intermediate quantities are **unrounded**. Only reported money amounts are
rounded, and only at the end (§4).

1. **Context.** Join the service to its customer, the customer to its market.
2. **Volume (yd³).** `volume_yd3 = volume_value` if unit is `yd3`;
   `volume_value / gal_per_yd3` if unit is `gal`.
3. **Monthly lifts.** `monthly_lifts = quantity × pickups_per_week × 52 / 12`.
4. **Tons.** `monthly_tons = volume_yd3 × fill_factor × density_lb_per_yd3 × monthly_lifts / 2000`.
5. **Disposal rate (as-of).** The single `disposal_rates` row for the market's
   `disposal_site_id` and the service `material` with
   `effective_from ≤ quote_date < effective_to` (open `effective_to` = no upper bound).
   If no row exists the service is **UNPRICEABLE** (§5). A missing rate is never zero.
6. **Disposal cost.** `disposal_cost = monthly_tons × rate_per_ton`.
7. **Haul cost.** `haul_cost = monthly_lifts × minutes_per_lift / 60 × labor_rate_per_hour`.
8. **Rental cost.** `rental_cost = quantity × monthly_rental`.
9. **Base cost.** `base_cost = disposal_cost + haul_cost + rental_cost`.
10. **List price.** `list_price = base_cost × (1 + margin_pct)` using the customer's segment.
11. **Discounted price.** `discounted_price = list_price × (1 − d)`, where
    `d = discount_pct`, and a null `discount_pct` means `d = 0`.
12. **Fuel surcharge.** Take the `fuel_index` row for the market's `region` whose
    week contains the quote date: `week_start ≤ quote_date < week_start + 7 days`.
    `steps = max(0, floor((price_per_gal − fuel_base_price) / fuel_step))`, computed
    exactly (a price of 3.800 gives 8 steps, not 7).
    `fuel_pct = steps × fuel_step_pct`; `fuel_amount = discounted_price × fuel_pct`.
13. **Subtotal.** `subtotal = discounted_price + fuel_amount`.
14. **Final price.** `rounded_subtotal = round_half_up(subtotal, 2)`.
    If `rounded_subtotal < min_monthly_charge` then `final_price = min_monthly_charge`
    and `min_charge_applied = true`; otherwise `final_price = rounded_subtotal`.

## 4. Rounding

`round_half_up` rounds to the nearest cent, ties away from zero (2.345 → 2.35).
Reported components (`disposal_cost`, `haul_cost`, `rental_cost`, `fuel_amount`)
are each rounded half-up to cents **for display only**; the final price is computed
from unrounded components, so displayed components need not sum to the final price.

## 5. Decisions (business outcomes)

| Output | Rule |
|---|---|
| `quote_status` | `PRICED`, or `UNPRICEABLE` if step 5 finds no rate (all money outputs null) |
| `min_charge_applied` | as in step 14 |
| `requires_approval` | `true` if `(discounted_price − base_cost) / discounted_price < approval_margin_floor` **or** `final_price ≥ large_account_threshold` |
| `fuel_steps` | the integer `steps` from step 12 |

A **decision change** between two systems is any difference in `quote_status`,
`min_charge_applied`, `requires_approval`, or `fuel_steps`, or a `final_price`
difference of at least $0.01.
