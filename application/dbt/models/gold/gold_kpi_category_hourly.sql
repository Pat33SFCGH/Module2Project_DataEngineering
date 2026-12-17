{{
  config(
    materialized='table',
    schema='instacart_gold',
    alias='gold_kpi_category_hourly',
    cluster_by=['order_dow', 'order_hour_of_day']
  )
}}

select
    order_dow,
    case order_dow
        when 0 then 'Sunday'
        when 1 then 'Monday'
        when 2 then 'Tuesday'
        when 3 then 'Wednesday'
        when 4 then 'Thursday'
        when 5 then 'Friday'
        when 6 then 'Saturday'
    end as day_name,
    order_hour_of_day,
    department,
    aisle,
    product_name,
    count(*) as item_volume,
    sum(reordered) as reorder_volume,
    sum(add_to_cart_order) as total_cart_position
from {{ ref('fact_order_products') }}
where product_name is not null
group by 1, 2, 3, 4, 5, 6