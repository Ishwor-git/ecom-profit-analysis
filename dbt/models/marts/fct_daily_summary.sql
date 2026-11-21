-- Grain
--   fct_channel_daily : one row per channel × day (full grid, 5 channels)
--   output            : one row per day
-- No joins: the channel rows are summed per day. Every day in the range is
-- present because fct_channel_daily is a full grid.
--
-- revenue = gross revenue (price + freight), the same definition as
-- fct_order_profit.gross_revenue (checked by a singular test).
-- profit_after_ads = contribution margin − ad spend (CLAUDE.md).
-- mer = total revenue ÷ total ad spend (all channels, incl. Email/Organic);
--   null on days with no spend. Re-aggregate as sum(revenue) ÷ sum(ad_spend).

with channel_daily as (

    select * from {{ ref('fct_channel_daily') }}

),

daily as (

    select
        date,
        sum(orders)                 as orders,
        sum(new_customers)          as new_customers,
        sum(revenue)                as revenue,
        sum(spend)                  as ad_spend,
        sum(contribution_margin)    as contribution_margin
    from channel_daily
    group by date

)

select
    date,
    orders,
    new_customers,
    revenue,
    ad_spend,
    contribution_margin,
    contribution_margin - ad_spend          as profit_after_ads,
    safe_divide(revenue, ad_spend)          as mer

from daily
