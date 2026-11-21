-- stg_fee_rules must have exactly one row.
-- 0 rows -> every order's payment fee would be null.
-- 2+ rows -> joining it to orders would duplicate every order.
-- A singular test fails if it returns any rows.

select count(*) as row_count
from {{ ref('stg_fee_rules') }}
having count(*) != 1
