{{ config(materialized='table') }}

select
    order_id::integer as order_id,
    user_id::integer as user_id,
    eval_set::text as eval_set,
    order_number::integer as order_number,
    order_dow::integer as order_dow,
    order_hour_of_day::integer as order_hour_of_day,
    days_since_prior_order::float as days_since_prior_order
from {{ source('raw_instacart', 'orders') }}
