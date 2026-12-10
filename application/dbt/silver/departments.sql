{{
    config(
        materialized='table',
        schema='instacart_silver',
        alias='departments',
        post_hook="ALTER TABLE {{ this }} ADD PRIMARY KEY (department_id) NOT ENFORCED"
    )
}}

WITH raw_departments AS (
    SELECT *
    FROM {{ source('instacart_bronze', 'departments') }}
),

cleaned_departments AS (
    SELECT
        SAFE_CAST(department_id AS INT64) AS department_id,
        INITCAP(TRIM(CAST(department AS STRING))) AS department
    FROM raw_departments
)

SELECT * EXCEPT(row_num)
FROM (
    SELECT
        department_id,
        department,
        ROW_NUMBER() OVER (PARTITION BY department_id ORDER BY department) AS row_num
    FROM cleaned_departments
    WHERE department_id IS NOT NULL
    AND COALESCE(department, '') != ''
)
WHERE row_num = 1