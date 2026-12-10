{{
    config(
        materialized='table',
        schema='instacart_silver',
        alias='products',
        post_hook=[
            "ALTER TABLE {{ this }} ADD PRIMARY KEY (product_id) NOT ENFORCED",
            "ALTER TABLE {{ this }} ADD FOREIGN KEY (department_id) REFERENCES {{ ref('departments') }} (department_id) NOT ENFORCED",
            "ALTER TABLE {{ this }} ADD FOREIGN KEY (aisle_id) REFERENCES {{ ref('aisles') }} (aisle_id) NOT ENFORCED"
        ]
    )
}}

WITH raw_products AS (
    SELECT *
    FROM {{ source('instacart_bronze', 'products') }}
),

cleaned_products AS (
    SELECT
        SAFE_CAST(product_id AS INT64) AS product_id,
        --INITCAP(TRIM(CAST(product_name AS STRING), '" ')) AS product_name,
        REPLACE(INITCAP(REPLACE(TRIM(CAST(product_name AS STRING)), r'\"', '"')), ' X ', ' x ') AS product_name,
        SAFE_CAST(aisle_id AS INT64) AS aisle_id,
        SAFE_CAST(department_id AS INT64) AS department_id
    FROM raw_products
)

SELECT * EXCEPT(row_num)
FROM (
    SELECT
        product_id,
        product_name,
        aisle_id,
        department_id,
        ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY product_name) AS row_num
    FROM cleaned_products
    WHERE product_id IS NOT NULL
    AND COALESCE(product_name, '') != ''
)
WHERE row_num = 1