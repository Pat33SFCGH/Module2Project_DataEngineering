{{ config(materialized='table') }}

select
    department_id::integer as department_id,
    department::text as department
from {{ source('raw_instacart', 'departments') }}
