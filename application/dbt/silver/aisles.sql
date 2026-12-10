{{
    config(
        materialized='table',
        schema='instacart_silver',
        alias='aisles',
        post_hook="ALTER TABLE {{ this }} ADD PRIMARY KEY (aisle_id) NOT ENFORCED"
    )
}}

WITH raw_aisles AS (
    SELECT *
    FROM {{ source('instacart_bronze', 'aisles') }}
),

cleaned_aisles AS (
    SELECT
        SAFE_CAST(aisle_id AS INT64) AS aisle_id,
        INITCAP(TRIM(CAST(aisle AS STRING))) AS aisle
    FROM raw_aisles
)

SELECT * EXCEPT(row_num)
FROM (
    SELECT
        aisle_id,
        aisle,
        ROW_NUMBER() OVER (PARTITION BY aisle_id ORDER BY aisle) AS row_num
    FROM cleaned_aisles
    WHERE aisle_id IS NOT NULL
    AND COALESCE(aisle, '') != ''
)
WHERE row_num = 1