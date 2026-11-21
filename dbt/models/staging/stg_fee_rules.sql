-- Grain
--   source fee_rules (simulated) : single row
--   output stg_fee_rules         : single row
-- No joins. Fee = paid_usd × pct_fee + fixed_fee_usd per order, on the
-- non-voucher amount only (applied in marts). Already USD.
-- Exactly-one-row is enforced by tests/assert_fee_rules_single_row.sql.

with fee_rules as (

    select * from {{ source('raw', 'fee_rules') }}

)

select
    pct_fee,
    fixed_fee_usd

from fee_rules
