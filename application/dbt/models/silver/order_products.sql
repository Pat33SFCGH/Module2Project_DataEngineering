{{
    config(
        materialized='table',
        schema='instacart_silver',
        alias='order_products',
        post_hook=[
            """
            ALTER TABLE {{ this }}
                ADD PRIMARY KEY (order_id, product_id, add_to_cart_order) NOT ENFORCED,
                ADD CONSTRAINT fk_order_products_order FOREIGN KEY (order_id) REFERENCES {{ ref('orders') }} (order_id) NOT ENFORCED,
                ADD CONSTRAINT fk_order_products_product FOREIGN KEY (product_id) REFERENCES {{ ref('products') }} (product_id) NOT ENFORCED
            """
        ]
    )
}}

SELECT
    order_id,
    product_id,
    add_to_cart_order,
    reordered,
    'prior' AS eval_set
FROM {{ ref('order_products__prior') }}

UNION ALL

SELECT
    order_id,
    product_id,
    add_to_cart_order,
    reordered,
    'train' AS eval_set
FROM {{ ref('order_products__train') }}