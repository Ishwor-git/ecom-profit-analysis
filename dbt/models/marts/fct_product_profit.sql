-- Grain
--   stg_order_items  : one row per order line (category, price, freight, COGS)
--   fct_order_profit : one row per order (status, date, order-level costs;
--                      canceled orders already have every money column = 0)
--   lines            : one row per order line (items joined many-to-one to orders)
--   output           : one row per category × month
--
-- Owner decisions (CLAUDE.md, "fct_product_profit decisions"):
--   revenue = product price; profit = revenue − COGS − refunds − shipping
--   subsidy − allocated discounts − allocated payment fees.
-- Order-level costs are spread over the order's lines:
--   refunds, discounts, payment fees -> by the line's share of order price
--     (for refunds this is exact: refund = refund_share × price)
--   shipping cost                    -> by the line's share of order freight
--     (exact: order shipping cost = order freight × one cost_factor)
-- Because every order-level amount is fully allocated, category profit sums
-- to fct_order_profit.contribution_margin over orders that have items.

with items as (

    select * from {{ ref('stg_order_items') }}

),

orders as (

    select * from {{ ref('fct_order_profit') }}

),

lines as (

    select
        items.order_id,
        items.category,
        date_trunc(orders.order_date, month)                       as month,
        orders.is_canceled,
        orders.status,
        orders.is_refunded,

        -- shares of the order, from the (un-zeroed) line values
        safe_divide(items.price_usd,
            sum(items.price_usd) over (partition by items.order_id))    as price_share,
        safe_divide(items.freight_usd,
            sum(items.freight_usd) over (partition by items.order_id))  as freight_share,

        -- line-level money; canceled orders count as 0 (owner rule)
        if(orders.is_canceled, 0, items.price_usd)                  as revenue,
        if(orders.is_canceled, 0, items.cogs_usd)                   as cogs,
        if(orders.is_canceled, 0, items.freight_usd)                as freight_charged,

        -- order-level money from fct_order_profit (already 0 when canceled)
        orders.refunds,
        orders.discounts,
        orders.payment_fees,
        orders.shipping_cost

    from items
    inner join orders
        on items.order_id = orders.order_id

),

allocated as (

    select
        category,
        month,
        is_canceled,
        status,
        is_refunded,
        revenue,
        cogs,
        refunds       * coalesce(price_share, 0)                   as refunds,
        discounts     * coalesce(price_share, 0)                   as discounts,
        payment_fees  * coalesce(price_share, 0)                   as payment_fees,
        shipping_cost * coalesce(freight_share, 0) - freight_charged as shipping_subsidy

    from lines

),

final as (

    select
        concat(category, '-', format_date('%Y-%m', month))         as category_month_key,
        category,
        month,

        countif(not is_canceled)                                   as units,
        countif(status = 'delivered')                              as delivered_units,
        countif(is_refunded)                                       as refunded_units,

        sum(revenue)                                               as revenue,
        sum(cogs)                                                  as cogs,
        sum(refunds)                                               as refunds,
        sum(shipping_subsidy)                                      as shipping_subsidy,
        sum(discounts)                                             as discounts,
        sum(payment_fees)                                          as payment_fees,
        sum(revenue - cogs - refunds - shipping_subsidy - discounts - payment_fees)
                                                                   as profit

    from allocated
    group by category, month

)

select
    *,
    safe_divide(profit, revenue)                                   as margin_pct,
    safe_divide(refunded_units, delivered_units)                   as return_rate
from final
