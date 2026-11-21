-- Grain
--   source olist_orders_dataset    : one row per order
--   source olist_customers_dataset : one row per customer_id (1:1 with orders)
--   output stg_orders              : one row per order
-- Join is on customer_id, one-to-one, so it cannot duplicate orders.

with orders as (

    select * from {{ source('raw', 'olist_orders_dataset') }}

),

customers as (

    select customer_id, customer_unique_id
    from {{ source('raw', 'olist_customers_dataset') }}

)

select
    orders.order_id,
    orders.customer_id,
    customers.customer_unique_id,
    orders.order_status                                   as status,
    -- canceled + unavailable are excluded from revenue in marts (CLAUDE.md)
    orders.order_status in ('canceled', 'unavailable')    as is_canceled,
    date(orders.order_purchase_timestamp)                 as order_date,
    orders.order_purchase_timestamp                       as purchased_at,
    orders.order_approved_at                              as approved_at,
    orders.order_delivered_carrier_date                   as delivered_to_carrier_at,
    orders.order_delivered_customer_date                  as delivered_at,
    orders.order_estimated_delivery_date                  as estimated_delivery_at

from orders
left join customers
    on orders.customer_id = customers.customer_id
