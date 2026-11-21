-- Grain
--   source olist_order_payments_dataset : one row per payment (several per order possible)
--   output stg_payments                 : one row per order that has payments
-- No joins: payments are aggregated (group by order_id).
-- Vouchers are discounts (CLAUDE.md): kept apart from real money, because
-- payment fees apply only to the non-voucher amount.
-- Money: BRL in source, converted to USD here with var('fx_brl_per_usd').

with payments as (

    select * from {{ source('raw', 'olist_order_payments_dataset') }}

)

select
    order_id,
    sum(case when payment_type != 'voucher' then payment_value else 0 end)
        / {{ var('fx_brl_per_usd') }}                         as paid_usd,
    sum(case when payment_type = 'voucher' then payment_value else 0 end)
        / {{ var('fx_brl_per_usd') }}                         as voucher_usd,
    sum(payment_value) / {{ var('fx_brl_per_usd') }}          as total_payment_usd,
    count(*)                                                  as payment_rows,
    countif(payment_type = 'voucher') > 0                     as has_voucher

from payments
group by order_id
