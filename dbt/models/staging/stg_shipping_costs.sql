-- Grain
--   source shipping_costs (simulated) : one row per order that has items
--   output stg_shipping_costs         : one row per order that has items
-- No joins, no aggregation.
-- Money: BRL in source, converted to USD here with var('fx_brl_per_usd').

with shipping as (

    select * from {{ source('raw', 'shipping_costs') }}

)

select
    order_id,
    freight_charged_brl / {{ var('fx_brl_per_usd') }}     as freight_usd,
    shipping_cost_brl / {{ var('fx_brl_per_usd') }}       as shipping_cost_usd,
    cost_factor

from shipping
