{{ config(materialized='table') }}

select
    aisle_id::integer as aisle_id,
    aisle::text as aisle
from {{ source('raw_instacart', 'aisles') }}
