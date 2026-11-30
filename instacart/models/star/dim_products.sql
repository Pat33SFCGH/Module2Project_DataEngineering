{{ config(materialized='table') }}

select
    p.product_id,
    trim(p.product_name) as product_name,
    p.aisle_id,
    trim(a.aisle) as aisle_name,
    p.department_id,
    trim(d.department) as department_name
from {{ ref('stg_products') }} p
left join {{ ref('stg_aisles') }} a
    on p.aisle_id = a.aisle_id
left join {{ ref('stg_departments') }} d
    on p.department_id = d.department_id
