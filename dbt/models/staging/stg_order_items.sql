-- Grain
--   source olist_order_items_dataset         : one row per order line (order_id + order_item_id)
--   source olist_products_dataset            : one row per product
--   source product_category_name_translation : one row per Portuguese category
--   source product_costs (simulated)         : one row per product
--   output stg_order_items                   : one row per order line
-- All joins are many-to-one lookups (line -> product -> category), so the
-- output keeps exactly one row per order line.
-- Money: BRL in source, converted to USD here with var('fx_brl_per_usd').

with items as (

    select * from {{ source('raw', 'olist_order_items_dataset') }}

),

products as (

    select product_id, product_category_name
    from {{ source('raw', 'olist_products_dataset') }}

),

translation as (

    select product_category_name, product_category_name_english
    from {{ source('raw', 'product_category_name_translation') }}

),

product_costs as (

    select product_id, cogs_pct
    from {{ source('raw', 'product_costs') }}

)

select
    concat(items.order_id, '-', cast(items.order_item_id as string)) as order_item_key,
    items.order_id,
    items.order_item_id,
    items.product_id,
    items.seller_id,

    -- English name; Portuguese if no translation exists; 'unknown' if no category
    coalesce(
        translation.product_category_name_english,
        products.product_category_name,
        'unknown'
    )                                                         as category,

    items.price / {{ var('fx_brl_per_usd') }}                 as price_usd,
    items.freight_value / {{ var('fx_brl_per_usd') }}         as freight_usd,
    product_costs.cogs_pct,
    items.price / {{ var('fx_brl_per_usd') }}
        * product_costs.cogs_pct                              as cogs_usd

from items
left join products
    on items.product_id = products.product_id
left join translation
    on products.product_category_name = translation.product_category_name
left join product_costs
    on items.product_id = product_costs.product_id
