-- Grain
--   source order_channel (simulated) : one row per order (all statuses)
--   output stg_order_channel         : one row per order
-- No joins, no aggregation. First-touch channel per order (CLAUDE.md).

with order_channel as (

    select * from {{ source('raw', 'order_channel') }}

)

select
    order_id,
    channel

from order_channel
