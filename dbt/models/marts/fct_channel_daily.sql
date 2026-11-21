-- Grain
--   fct_order_profit : one row per order          -> aggregated to channel × day
--   stg_ad_spend     : one row per paid channel × day (Meta, Google, TikTok)
--   grid             : every channel (5) × every day in the order date range
--   output           : one row per channel × day (full grid, zero rows filled)
-- Both inputs are aggregated to channel × day BEFORE joining, so the joins to
-- the grid are one-to-one.
--
-- Owner decisions (CLAUDE.md, "fct_channel_daily decisions"):
--   all 5 channels; true ROAS on gross revenue; orders = orders with a sale;
--   break-even ROAS included; ratio parts stored. Ratios are null when the
--   denominator is 0 (e.g. Email/Organic have no spend). Break-even ROAS is
--   null when contribution margin <= 0 (no ROAS can break even then).
-- Re-aggregate ratios in the dashboard from the parts, e.g.
--   true ROAS for a month = sum(revenue) ÷ sum(spend), never avg(true_roas).

with orders as (

    select * from {{ ref('fct_order_profit') }}

),

ad_spend as (

    select * from {{ ref('stg_ad_spend') }}

),

channels as (

    select distinct channel from orders

),

days as (

    select day
    from unnest(generate_date_array(
        (select min(order_date) from orders),
        (select max(order_date) from orders)
    )) as day

),

grid as (

    select channels.channel, days.day as date
    from channels
    cross join days

),

orders_daily as (

    -- One row per channel × day that has orders.
    select
        channel,
        order_date                    as date,
        countif(has_sale)             as orders,
        countif(is_new_customer)      as new_customers,
        sum(gross_revenue)            as revenue,
        sum(contribution_margin)      as contribution_margin
    from orders
    group by channel, order_date

),

joined as (

    select
        grid.channel,
        grid.date,
        coalesce(ad_spend.spend_usd, 0)                  as spend,
        coalesce(orders_daily.orders, 0)                 as orders,
        coalesce(orders_daily.new_customers, 0)          as new_customers,
        coalesce(orders_daily.revenue, 0)                as revenue,
        coalesce(orders_daily.contribution_margin, 0)    as contribution_margin,
        coalesce(ad_spend.platform_conversions, 0)       as platform_conversions,
        coalesce(ad_spend.platform_revenue_usd, 0)       as platform_revenue
    from grid
    left join orders_daily
        on grid.channel = orders_daily.channel
       and grid.date = orders_daily.date
    left join ad_spend
        on grid.channel = ad_spend.channel
       and grid.date = ad_spend.date

)

select
    concat(channel, '-', cast(date as string))           as channel_date_key,
    channel,
    date,

    -- parts
    spend,
    orders,
    new_customers,
    revenue,
    contribution_margin,
    platform_conversions,
    platform_revenue,

    -- ratios (null when the denominator is 0)
    safe_divide(revenue, spend)                          as true_roas,
    safe_divide(platform_revenue, spend)                 as platform_roas,
    safe_divide(contribution_margin, spend)              as profit_roas,
    safe_divide(spend, new_customers)                    as cac,
    if(contribution_margin > 0,
       revenue / contribution_margin, null)              as break_even_roas

from joined
