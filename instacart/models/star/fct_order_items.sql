{{ config(materialized='table') }}

select
    op.order_id,
    o.user_id,
    op.product_id,
    o.eval_set,
    o.order_number,
    o.order_dow,
    o.order_hour_of_day,
    o.days_since_prior_order,
    (o.order_number = 1) as is_first_order,
    op.add_to_cart_order,
    (op.reordered = 1) as is_reordered
from {{ ref('stg_order_products') }} op
inner join {{ ref('stg_orders') }} o
    on op.order_id = o.order_id
