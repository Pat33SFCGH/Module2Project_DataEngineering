{{
  config(
    materialized='table',
    schema='instacart_gold',
    alias='fact_order_products',
    cluster_by=['order_dow', 'order_hour_of_day']
  )
}}

with order_products as (
    select
        order_id,
        product_id,
        add_to_cart_order,
        reordered
    from {{ ref('order_products') }}
),

orders as (
    select
        order_id,
        user_id,
        eval_set,
        order_number,
        order_dow,
        order_hour_of_day,
        days_since_prior_order
    from {{ ref('orders') }}
),

products as (
    select
        product_id,
        product_name,
        aisle_id,
        department_id
    from {{ ref('products') }}
),

products_missing as (
    select
        product_id,
        updated_aisle_id,
        updated_department_id
    from {{ ref('products_missing') }}
),

aisles as (
    select
        aisle_id,
        aisle
    from {{ ref('aisles') }}
),

departments as (
    select
        department_id,
        department
    from {{ ref('departments') }}
),

products_resolved as (
    select
        p.product_id,
        p.product_name,
        coalesce(pm.updated_aisle_id, p.aisle_id) as final_aisle_id,
        coalesce(pm.updated_department_id, p.department_id) as final_department_id
    from products as p
    left join products_missing as pm
        on p.product_id = pm.product_id
)

select
    -- Order details
    o.order_id,
    o.user_id,
    o.eval_set,
    o.order_number,
    o.order_dow,
    o.order_hour_of_day,
    o.days_since_prior_order,

    -- Product & Category details
    pr.product_name,
    a.aisle,
    d.department,

    -- Line-item metrics
    op.add_to_cart_order,
    op.reordered

from order_products as op
inner join orders as o
    on op.order_id = o.order_id
left join products_resolved as pr
    on op.product_id = pr.product_id
left join aisles as a
    on pr.final_aisle_id = a.aisle_id
left join departments as d
    on pr.final_department_id = d.department_id