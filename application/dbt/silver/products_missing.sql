{{
    config(
        materialized='incremental',
        unique_key='product_id',
        incremental_strategy='merge',
        merge_update_columns=['product_name', 'aisle_id', 'department_id'],
        schema='instacart_silver',
        alias='products_missing',
        post_hook=[
            "ALTER TABLE {{ this }} DROP PRIMARY KEY IF EXISTS",
            "ALTER TABLE {{ this }} DROP CONSTRAINT IF EXISTS fk_products_missing_aisle",
            "ALTER TABLE {{ this }} DROP CONSTRAINT IF EXISTS fk_products_missing_department",
            "ALTER TABLE {{ this }} DROP CONSTRAINT IF EXISTS fk_products_missing_updated_aisle",
            "ALTER TABLE {{ this }} DROP CONSTRAINT IF EXISTS fk_products_missing_updated_department",
            "ALTER TABLE {{ this }} ADD PRIMARY KEY (product_id) NOT ENFORCED",
            "ALTER TABLE {{ this }} ADD CONSTRAINT fk_products_missing_aisle FOREIGN KEY (aisle_id) REFERENCES {{ ref('aisles') }} (aisle_id) NOT ENFORCED",
            "ALTER TABLE {{ this }} ADD CONSTRAINT fk_products_missing_department FOREIGN KEY (department_id) REFERENCES {{ ref('departments') }} (department_id) NOT ENFORCED",
            "ALTER TABLE {{ this }} ADD CONSTRAINT fk_products_missing_updated_aisle FOREIGN KEY (updated_aisle_id) REFERENCES {{ ref('aisles') }} (aisle_id) NOT ENFORCED",
            "ALTER TABLE {{ this }} ADD CONSTRAINT fk_products_missing_updated_department FOREIGN KEY (updated_department_id) REFERENCES {{ ref('departments') }} (department_id) NOT ENFORCED"
        ]
    )
}}

SELECT
    product_id,
    product_name,
    aisle_id,
    department_id,
    CAST(NULL AS TIMESTAMP) AS updated_time,
    CAST(NULL AS INT64) AS updated_aisle_id,
    CAST(NULL AS INT64) AS updated_department_id
FROM {{ ref('products') }}
WHERE aisle_id = 100
   OR department_id = 21