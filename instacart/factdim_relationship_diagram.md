# fct_, dim_ Relationship Diagram

# Script
// ---------------------------------------------------------------------------
// 1. DIMENSION: Products
// ---------------------------------------------------------------------------
Table "dim_products" {
  "product_id" integer [PK]
  "product_name" text
  "aisle_id" integer
  "aisle_name" text
  "department_id" integer
  "department_name" text
}

// ---------------------------------------------------------------------------
// 2. FACT: Orders (Order-level ledger)
// ---------------------------------------------------------------------------
Table "fct_orders" {
  "order_id" integer [PK]
  "user_id" integer
  "order_number" integer
  "order_day_of_week" integer
  "order_day_name" text
  "order_hour_of_day" integer
  "days_since_prior_order" float
  "basket_size" integer
  "reorder_count" integer
  "first_time_item_count" integer
  "reorder_ratio_pct" float
}

// ---------------------------------------------------------------------------
// 3. FACT: Order Products (Line-item ledger)
// ---------------------------------------------------------------------------
Table "fct_order_products" {
  "order_id" integer
  "product_id" integer
  "user_id" integer
  "aisle_id" integer
  "department_id" integer
  "order_number" integer
  "order_day_of_week" integer
  "order_day_name" text
  "order_hour_of_day" integer
  "days_since_prior_order" float
  "add_to_cart_order" integer
  "is_reordered" boolean
  "source_set" text
  "order_item_count" integer

  // Composite Primary Key (Optional but highly recommended for line-items)
  Note: 'Composite primary key: (order_id, product_id)'
}

// ---------------------------------------------------------------------------
// RELATIONSHIPS
// ---------------------------------------------------------------------------

// 1. Each line item in fct_order_products belongs to exactly one parent order in fct_orders
Ref: fct_order_products.order_id > fct_orders.order_id

// 2. Each line item in fct_order_products maps to exactly one product in dim_products
Ref: fct_order_products.product_id > dim_products.product_id
