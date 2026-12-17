{{
  config(
    materialized='table',
    schema='instacart_gold',
    alias='gold_market_basket_hourly',
    cluster_by=['order_dow', 'order_hour_of_day']
  )
}}

with base_orders as (
    select distinct
        order_id,
        order_dow,
        order_hour_of_day,
        product_name,
        department
    from {{ ref('fact_order_products') }}
    where product_name is not null
),

-- Identify overall Top 10% High-Basket and Bottom 50% Low-Basket products
product_ranks as (
    select
        product_name,
        department,
        percent_rank() over (order by count(*) asc) as volume_percentile
    from base_orders
    group by 1, 2
),

high_basket_items as (
    select
        b.order_id,
        b.order_dow,
        b.order_hour_of_day,
        b.product_name,
        b.department
    from base_orders as b
    inner join product_ranks as pr
        on b.product_name = pr.product_name
    where pr.volume_percentile >= 0.90
),

low_basket_items as (
    select
        b.order_id,
        b.order_dow,
        b.order_hour_of_day,
        b.product_name,
        b.department
    from base_orders as b
    inner join product_ranks as pr
        on b.product_name = pr.product_name
    where pr.volume_percentile <= 0.50
)

-- Store raw hourly co-occurrences so Streamlit can dynamically aggregate any slider range
select
    h.order_dow,
    h.order_hour_of_day,
    h.product_name as high_basket_product,
    h.department as high_basket_dept,
    l.product_name as low_basket_product,
    l.department as low_basket_dept,
    count(*) as bought_together_orders
from high_basket_items as h
inner join low_basket_items as l
    on h.order_id = l.order_id
    and h.order_dow = l.order_dow
    and h.order_hour_of_day = l.order_hour_of_day
    and h.product_name != l.product_name
group by 1, 2, 3, 4, 5, 6
