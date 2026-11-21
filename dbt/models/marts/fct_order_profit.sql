-- Grain
--   stg_orders         : one row per order            (base)
--   stg_order_items    : one row per order line       -> summed to one row per order first
--   stg_payments       : one row per order (1 order has none)
--   stg_shipping_costs : one row per order with items
--   stg_returns        : one row per delivered order
--   stg_order_channel  : one row per order
--   stg_fee_rules      : single row (cross join is safe: tested to have exactly 1 row)
--   output             : one row per order (all statuses; canceled = all money 0)
--
-- Owner decisions (CLAUDE.md, "fct_order_profit decisions"):
--   gross revenue = price + freight; canceled/unavailable orders AND orders
--   with no items = every money column 0 (no products, so no sale);
--   refunds = refund_share × product value (price only); payment fee only when
--   paid > 0; new customer = first NON-canceled order per customer_unique_id.

with orders as (

    select * from {{ ref('stg_orders') }}

),

items as (

    -- One row per order: sum the order lines.
    select
        order_id,
        sum(price_usd)   as price_usd,
        sum(freight_usd) as freight_usd,
        sum(cogs_usd)    as cogs_usd
    from {{ ref('stg_order_items') }}
    group by order_id

),

payments as (

    select * from {{ ref('stg_payments') }}

),

shipping as (

    select * from {{ ref('stg_shipping_costs') }}

),

returns as (

    select * from {{ ref('stg_returns') }}

),

channels as (

    select * from {{ ref('stg_order_channel') }}

),

fee_rules as (

    select * from {{ ref('stg_fee_rules') }}

),

first_orders as (

    -- Each customer's first order WITH A SALE (by purchase time):
    -- not canceled and has items. Other orders are never a first order.
    select order_id
    from (
        select
            order_id,
            row_number() over (
                partition by customer_unique_id
                order by purchased_at, order_id
            ) as order_number
        from orders
        where not is_canceled
          and order_id in (select order_id from items)
    )
    where order_number = 1

),

flagged as (

    -- has_sale = false for canceled/unavailable orders and orders with no items.
    -- Every money column is zeroed for these (owner rule).
    select
        orders.*,
        items.order_id is not null                          as has_items,
        not orders.is_canceled and items.order_id is not null as has_sale
    from orders
    left join items on orders.order_id = items.order_id

),

joined as (

    -- One row per order. Every join here is 1:1 (or the single fee row).
    -- Money inputs are zeroed ONCE here when there is no sale, and blanks
    -- (no payment / shipping / return row) become 0.
    select
        orders.order_id,
        orders.order_date,
        orders.customer_unique_id,
        orders.status,
        orders.is_canceled,
        orders.has_items,
        orders.has_sale,
        channels.channel,
        first_orders.order_id is not null as is_new_customer,

        case when not orders.has_sale then 0 else coalesce(items.price_usd, 0) end              as price_usd,
        case when not orders.has_sale then 0 else coalesce(items.freight_usd, 0) end            as freight_usd,
        case when not orders.has_sale then 0 else coalesce(items.cogs_usd, 0) end               as cogs_usd,
        case when not orders.has_sale then 0 else coalesce(payments.voucher_usd, 0) end         as voucher_usd,
        case when not orders.has_sale then 0 else coalesce(payments.paid_usd, 0) end            as paid_usd,
        case when not orders.has_sale then 0 else coalesce(shipping.shipping_cost_usd, 0) end   as shipping_cost_usd,
        case when not orders.has_sale then 0 else coalesce(returns.refund_share, 0) end         as refund_share,

        fee_rules.pct_fee,
        fee_rules.fixed_fee_usd

    from flagged as orders
    left join items        on orders.order_id = items.order_id
    left join payments     on orders.order_id = payments.order_id
    left join shipping     on orders.order_id = shipping.order_id
    left join returns      on orders.order_id = returns.order_id
    left join channels     on orders.order_id = channels.order_id
    left join first_orders on orders.order_id = first_orders.order_id
    cross join fee_rules

),

components as (

    -- Each money component of the order, from the cleaned inputs.
    select
        order_id,
        order_date,
        customer_unique_id,
        status,
        is_canceled,
        has_items,
        has_sale,
        channel,
        is_new_customer,

        price_usd                                   as product_revenue,
        freight_usd                                 as freight_revenue,
        price_usd + freight_usd                     as gross_revenue,
        voucher_usd                                 as discounts,
        cogs_usd                                    as cogs,
        shipping_cost_usd                           as shipping_cost,
        case
            when paid_usd > 0 then paid_usd * pct_fee + fixed_fee_usd
            else 0
        end                                         as payment_fees,
        refund_share > 0                            as is_refunded,
        refund_share * price_usd                    as refunds

    from joined

),

final as (

    select
        *,
        -- CLAUDE.md: revenue − discounts − COGS − shipping cost − payment fees − refunds
        gross_revenue - discounts - cogs - shipping_cost - payment_fees - refunds
            as contribution_margin
    from components

)

select * from final
