{{ config(materialized='table') }}

with user_order_metrics as (
    select
        user_id,
        count(order_id) as total_orders,
        sum(total_items) as total_items_purchased,
        round(avg(total_items), 1) as avg_basket_size,
        sum(reordered_items) as total_reordered_items,
        round(avg(days_since_prior_order), 1) as avg_days_between_orders,
        max(order_number) as max_order_number
    from {{ ref('fct_orders') }}
    group by 1
)

select
    user_id,
    total_orders,
    total_items_purchased,
    avg_basket_size,
    total_reordered_items,
    round(
        coalesce(total_reordered_items::float / nullif(total_items_purchased, 0), 0) * 100, 
        1
    ) as user_reorder_rate_pct,
    coalesce(avg_days_between_orders, 0) as avg_days_between_orders,
    case
        when total_orders >= 20 then 'Power Shopper'
        when total_orders >= 5 then 'Regular'
        else 'Casual'
    end as customer_segment
from user_order_metrics
