-- No order may appear in more than one channel (CLAUDE.md).
-- Combines each order's channel from the source (stg_order_channel) and the
-- mart (fct_order_profit). Any order with more than one distinct channel
-- means a duplicate across channels or a mart that changed the channel.
-- A singular test fails if it returns any rows.

with all_channels as (

    select order_id, channel from {{ ref('stg_order_channel') }}
    union all
    select order_id, channel from {{ ref('fct_order_profit') }}

)

select
    order_id,
    count(distinct channel)             as channels,
    string_agg(distinct channel, ', ')  as channel_list
from all_channels
group by order_id
having count(distinct channel) > 1
