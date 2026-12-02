{{ config(materialized='table') }}

with order_summary as (
    select
        order_id,
        count(*) as total_items,
        sum(reordered) as reordered_items
    from {{ ref('stg_order_products') }}
    group by 1
)

select
    o.order_id,
    o.user_id,
    o.eval_set,
    o.order_number,
    o.order_dow,
    case o.order_dow
        when 0 then 'Sunday'
        when 1 then 'Monday'
        when 2 then 'Tuesday'
        when 3 then 'Wednesday'
        when 4 then 'Thursday'
        when 5 then 'Friday'
        when 6 then 'Saturday'
    end as order_day_name,
    o.order_hour_of_day,
    o.days_since_prior_order,
    (o.order_number = 1) as is_first_order,
    coalesce(s.total_items, 0) as total_items,
    coalesce(s.reordered_items, 0) as reordered_items
from {{ ref('stg_orders') }} o
left join order_summary s
    on o.order_id = s.order_id
