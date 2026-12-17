{{
    config(
        materialized='table',
        schema='instacart_silver',
        alias='orders',
        post_hook=[
            "ALTER TABLE {{ this }} ADD PRIMARY KEY (order_id) NOT ENFORCED"
        ]
    )
}}

WITH raw_orders AS (
    SELECT *
    FROM {{ source('instacart_bronze', 'orders') }}
),

cleaned_orders AS (
    SELECT
        SAFE_CAST(order_id AS INT64) AS order_id,
        SAFE_CAST(user_id AS INT64) AS user_id,
        TRIM(CAST(eval_set AS STRING)) AS eval_set,
        SAFE_CAST(order_number AS INT64) AS order_number,
        SAFE_CAST(order_dow AS INT64) AS order_dow,
        SAFE_CAST(order_hour_of_day AS INT64) AS order_hour_of_day,
        SAFE_CAST(days_since_prior_order AS INT64) AS days_since_prior_order
    FROM raw_orders
)

SELECT * EXCEPT(row_num)
FROM (
    SELECT
        order_id,
        user_id,
        eval_set,
        order_number,
        order_dow,
        order_hour_of_day,
        days_since_prior_order,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY user_id, order_number) AS row_num
    FROM cleaned_orders
    WHERE order_id IS NOT NULL
    AND COALESCE(eval_set, '') != ''
)
WHERE row_num = 1