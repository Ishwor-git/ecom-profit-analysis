-- Grain
--   source ad_spend_daily (simulated) : one row per paid channel × day
--   output stg_ad_spend               : one row per paid channel × day
-- No joins, no aggregation.
-- Money: spend is already USD (from config); platform revenue is BRL and is
-- converted here with var('fx_brl_per_usd').
-- true_orders is deliberately NOT passed on: a real ad-platform export would
-- not contain it, so marts must count true orders from the order data.

with ad_spend as (

    select * from {{ source('raw', 'ad_spend_daily') }}

)

select
    concat(channel, '-', cast(date as string))                as ad_spend_key,
    date,
    channel,
    spend_usd,
    platform_conversions,
    platform_revenue_brl / {{ var('fx_brl_per_usd') }}        as platform_revenue_usd

from ad_spend
