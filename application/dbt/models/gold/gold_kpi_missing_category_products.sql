{{
  config(
    materialized='table',
    schema='instacart_gold',
    alias='gold_kpi_missing_category_products'
  )
}}

with distinct_products as (
    select
        product_name,
        max(aisle) as aisle,
        max(department) as department,
        max(
            case
                when lower(coalesce(aisle, 'missing')) = 'missing'
                    or lower(coalesce(department, 'missing')) = 'missing'
                    then 1
                else 0
            end
        ) as is_missing_category
    from {{ ref('fact_order_products') }}
    where product_name is not null
    group by product_name
),

with_totals as (
    select
        product_name,
        aisle,
        department,
        is_missing_category,
        count(*) over () as total_distinct_products,
        sum(is_missing_category) over () as missing_category_products
    from distinct_products
)

select
    product_name,
    aisle,
    department,
    missing_category_products,
    total_distinct_products,
    round(
        100.0 * missing_category_products / nullif(total_distinct_products, 0),
        2
    ) as missing_category_pct
from with_totals
where is_missing_category = 1
order by product_name