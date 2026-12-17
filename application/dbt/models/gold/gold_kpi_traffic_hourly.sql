{{
  config(
    materialized='table',
    schema='instacart_gold',
    alias='gold_kpi_traffic_hourly',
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
    count(distinct order_id) as total_transactions,
    count(distinct user_id) as active_customers,
    count(*) as total_items
from {{ ref('fact_order_products') }}
group by 1, 2, 3