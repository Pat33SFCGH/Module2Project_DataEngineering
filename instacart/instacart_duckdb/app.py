import streamlit as st
import duckdb
import plotly.express as px

st.set_page_config(page_title="Instacart Analytics", layout="wide")
st.title("🛒 Instacart Customer & Order Analytics")

# Cache the read-only connection so queries run instantly
@st.cache_resource
def get_connection():
    return duckdb.connect("instacart.duckdb", read_only=True)

con = get_connection()

# --- Top KPI Row ---
kpis = con.execute("""
    SELECT 
        (SELECT COUNT(*) FROM dim_users) AS total_users,
        (SELECT COUNT(*) FROM fct_orders) AS total_orders,
        (SELECT COUNT(*) FROM fct_order_items) AS total_items,
        (SELECT ROUND(AVG(user_reorder_rate_pct), 1) FROM dim_users) AS avg_reorder_pct
""").fetchone()

col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Repeat Users", f"{kpis[0]:,}")
col2.metric("Total Orders", f"{kpis[1]:,}")
col3.metric("Total Items Ordered", f"{kpis[2]:,}")
col4.metric("Avg User Reorder Rate", f"{kpis[3]}%")

st.divider()

# --- Charts Row ---
left_col, right_col = st.columns(2)

with left_col:
    st.subheader("Orders by Day of Week")
    dow_df = con.execute("""
        SELECT order_dow, order_day_name, COUNT(*) AS orders
        FROM fct_orders
        GROUP BY 1, 2
        ORDER BY 1
    """).df()
    fig_dow = px.bar(dow_df, x="order_day_name", y="orders", color_discrete_sequence=["#43B02A"])
    st.plotly_chart(fig_dow, use_container_width=True)

with right_col:
    st.subheader("Top 10 Departments by Volume")
    dept_df = con.execute("""
        SELECT p.department_name, COUNT(*) AS items_sold
        FROM fct_order_items f
        JOIN dim_products p ON f.product_id = p.product_id
        GROUP BY 1
        ORDER BY 2 DESC
        LIMIT 10
    """).df()
    fig_dept = px.bar(dept_df, x="items_sold", y="department_name", orientation="h", color_discrete_sequence=["#FF7009"])
    fig_dept.update_layout(yaxis=dict(autorange="reversed"))
    st.plotly_chart(fig_dept, use_container_width=True)
