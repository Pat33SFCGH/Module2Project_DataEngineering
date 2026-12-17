{{
    config(
        materialized='table',
        schema='instacart_silver',
        alias='order_products__prior',
        post_hook=[
            "ALTER TABLE {{ this }} ADD PRIMARY KEY (order_id, product_id, add_to_cart_order) NOT ENFORCED",
            "ALTER TABLE {{ this }} ADD FOREIGN KEY (order_id) REFERENCES {{ ref('orders') }} (order_id) NOT ENFORCED",
            "ALTER TABLE {{ this }} ADD FOREIGN KEY (product_id) REFERENCES {{ ref('products') }} (product_id) NOT ENFORCED"
        ]
    )
}}

WITH raw_order_products__prior AS (
    SELECT *
    FROM {{ source('instacart_bronze', 'order_products__prior') }}
),

cleaned_order_products__prior AS (
    SELECT
        SAFE_CAST(order_id AS INT64) AS order_id,
        SAFE_CAST(product_id AS INT64) AS product_id,
        SAFE_CAST(add_to_cart_order AS INT64) AS add_to_cart_order,
        SAFE_CAST(reordered AS INT64) AS reordered
    FROM raw_order_products__prior
)

SELECT * EXCEPT(row_num)
FROM (
    SELECT
        order_id,
        product_id,
        add_to_cart_order,
        reordered,
        ROW_NUMBER() OVER (PARTITION BY order_id, product_id, add_to_cart_order ORDER BY reordered) AS row_num
    FROM cleaned_order_products__prior
    WHERE order_id IS NOT NULL
    AND product_id IS NOT NULL
    AND add_to_cart_order IS NOT NULL
)
WHERE row_num = 1