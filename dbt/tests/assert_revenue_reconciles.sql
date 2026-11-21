-- Total revenue must be the same at the start and end of the mart chain:
--   fct_order_profit (per order) -> fct_channel_daily -> fct_daily_summary (per day)
-- A difference means a join duplicated orders or a step dropped some.
-- Money is FLOAT64, so sums may differ in tiny decimals: allow 1 cent.
-- A singular test fails if it returns any rows.

with daily as (

    select sum(revenue) as total
    from {{ ref('fct_daily_summary') }}

),

orders as (

    select sum(gross_revenue) as total
    from {{ ref('fct_order_profit') }}

)

select
    daily.total                   as daily_summary_revenue,
    orders.total                  as order_profit_revenue,
    daily.total - orders.total    as difference
from daily
cross join orders
where abs(daily.total - orders.total) > 0.01
