-- Grain
--   source returns (simulated)               : one row per delivered order
--   source product_category_name_translation : one row per Portuguese category
--   output stg_returns                       : one row per delivered order
-- The join is a many-to-one lookup (order -> category), so no duplicates.
-- Category uses the same rule as stg_order_items: English, else Portuguese,
-- else 'unknown', so categories match across models.
-- refund_probability is deliberately NOT passed on: it is the simulation's
-- internal setting, not something a real returns system would record.

with returns as (

    select * from {{ source('raw', 'returns') }}

),

translation as (

    select product_category_name, product_category_name_english
    from {{ source('raw', 'product_category_name_translation') }}

)

select
    returns.order_id,
    coalesce(
        translation.product_category_name_english,
        returns.main_category,
        'unknown'
    )                                   as main_category,
    returns.review_score,
    returns.is_refunded,
    returns.refund_share

from returns
left join translation
    on returns.main_category = translation.product_category_name
