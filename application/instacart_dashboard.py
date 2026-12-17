import os
from datetime import datetime, timezone
from google.cloud import bigquery, storage
from dotenv import load_dotenv
import pandas as pd
import streamlit as st
import subprocess
import json
import plotly.express as px
import numpy as np
import plotly.graph_objects as go

st.set_page_config(page_title="Scalable Data Solutions: Big Data Engineering Essentials", layout="wide")

# CSS
st.markdown(
    """
    <style>
        /* Center the main title */
        h1 {
            text-align: center;
        }

        /* Increase tab font size and weight */
        [data-testid="stTabs"] [role="tab"],
        [data-testid="stTabs"] [role="tab"] * {
            font-size: 20px !important;
            font-weight: 600 !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Instacart Market Basket Analysis Dataset", anchor=False)

# Load variables from .env file if running locally
load_dotenv()

# 1. Dropdown selection (in sidebar or main page)
member_db = st.selectbox(
    "Select Member Database",
    options=["N.A.", "Patrick", "Jefri", "Jeremy", "Cheng Lin"],
    index=0,
)

# 2. Map dropdown value to the corresponding environment variable names
USER_CONFIG = {
    "Patrick": {
        "project_id": os.getenv("PAT_GCP_PROJECT_ID"),
        "bucket_name": os.getenv("PAT_GCS_BUCKET"),
        "dataset_bronze": os.getenv("PAT_BQ_DATASET_BRONZE"),
        "dataset_silver": os.getenv("PAT_BQ_DATASET_SILVER"),
        "dataset_gold": os.getenv("PAT_BQ_DATASET_GOLD"),
        "credentials": os.getenv("PAT_GOOGLE_APPLICATION_CREDENTIALS"),
    },
    "Jefri": {
        "project_id": os.getenv("JEF_GCP_PROJECT_ID"),
        "bucket_name": os.getenv("JEF_GCS_BUCKET"),
        "dataset": os.getenv("JEF_BQ_DATASET"),
    },
    "Jeremy": {
        "project_id": os.getenv("JER_GCP_PROJECT_ID"),
        "bucket_name": os.getenv("JER_GCS_BUCKET"),
        "dataset": os.getenv("JER_BQ_DATASET"),
    },
    "Cheng Lin": {
        "project_id": os.getenv("CL_GCP_PROJECT_ID"),
        "bucket_name": os.getenv("CL_GCS_BUCKET"),
        "dataset": os.getenv("CL_BQ_DATASET"),
    },
}

# 3. Extract the active configuration
if member_db != "N.A.":
    active_config = USER_CONFIG[member_db]
    project_id = active_config["project_id"]
    bucket_name = active_config["bucket_name"]
    dataset_bronze = active_config["dataset_bronze"]
    dataset_silver = active_config["dataset_silver"]
    dataset_gold = active_config["dataset_gold"]
    cred_path = active_config["credentials"]
else:
    project_id = None
    bucket_name = None
    dataset_bronze = None
    dataset_silver = None
    dataset_gold = None
    cred_path = None

# 4. Initialize GCP clients dynamically based on the selected member
@st.cache_resource
def get_gcp_clients(proj_id: str, credentials_path: str):
    if credentials_path and os.path.exists(credentials_path):
        storage_client = storage.Client.from_service_account_json(
            credentials_path, project=proj_id
        )
        bq_client = bigquery.Client.from_service_account_json(
            credentials_path, project=proj_id
        )
    else:
        # Falls back to default GOOGLE_APPLICATION_CREDENTIALS or local gcloud auth
        storage_client = storage.Client(project=proj_id)
        bq_client = bigquery.Client(project=proj_id)
    return storage_client, bq_client

# Create tabs
tab1, tab2, tab3 = st.tabs(["Data Ingestion", "Data Cleaning & Transformation", "Data Analysis & Serving"])

# Add content to each tab
with tab1:
    
    tab_Bronze1, tab_Bronze2, tab_Bronze3 = st.tabs(["Bronze Layer: Upload CSV to GCS Storage", "Bronze Layer: GCS Storage to GCS BigQuery", "Bronze Layer: DBT Expectation Test"])

    with tab_Bronze1:
        st.header("Bronze Layer: Raw CSV Ingestion to GCS", anchor=False)
        if member_db == "N.A.":
            st.warning(
                "Please select a **Member Database** from the dropdown above to enable GCS ingestion."
            )
        elif not project_id or not bucket_name:
            st.error(
                f"Missing GCP configuration in `.env` for **{member_db}** (`project_id` or `bucket_name`)."
            )
        else:
            st.caption(
                f"**Target Project:** `{project_id}` | **Target Bucket:** `gs://{bucket_name}`"
            )

            # Allow uploading single or multiple Instacart CSV files (e.g., orders.csv, products.csv)
            uploaded_files = st.file_uploader(
                "Upload raw Instacart CSV file(s)",
                type=["csv"],
                accept_multiple_files=True,
            )

            if uploaded_files:
                # Show file summary & quick read-only preview
                for file in uploaded_files:
                    file_size_mb = file.size / (1024 * 1024)
                    with st.expander(
                        f"Preview: {file.name} ({file_size_mb:.2f} MB)"
                    ):
                        file.seek(0)
                        preview_df = pd.read_csv(file, nrows=5)
                        st.dataframe(preview_df, use_container_width=True)
                        file.seek(0)  # Reset pointer after preview so raw upload isn't truncated!

                if st.button("Ingest File(s) to Bronze Layer (Storage)", type="primary"):
                    with st.spinner(
                        f"Uploading {len(uploaded_files)} file(s) to {member_db}'s GCS bucket..."
                    ):
                        try:
                            storage_client, _ = get_gcp_clients(
                                project_id, cred_path
                            )
                            bucket = storage_client.bucket(bucket_name)

                            now = datetime.now(timezone.utc)
                            date_partition = now.strftime("%Y%m%d")
                            timestamp = now.strftime("%Y%m%dT%H%M%SZ")

                            for file in uploaded_files:
                                # Use filename (without .csv) as subfolder for cleaner table separation
                                table_folder = os.path.splitext(file.name)[
                                    0
                                ].lower()
                                blob_path = f"bronze/instacart/{table_folder}/{date_partition}/{timestamp}_{file.name}"
                                blob = bucket.blob(blob_path)

                                # Attach ELT lineage metadata
                                blob.metadata = {
                                    "original_filename": file.name,
                                    "uploaded_by_member": member_db,
                                    "ingested_at_utc": now.isoformat(),
                                    "layer": "bronze",
                                }

                                # Stream exact raw bytes without modifying CSV formatting
                                file.seek(0)
                                blob.upload_from_file(file, content_type="text/csv")

                                st.success(
                                    f"Uploaded `{file.name}` → `gs://{bucket_name}/{blob_path}`"
                                )

                        except Exception as e:
                            st.error(f"Upload failed: {e}")
    with  tab_Bronze2:
        st.header("Bronze Layer: Load GCS Storage CSV to GCS BigQuery Bronze DataSet", anchor=False)

        if member_db == "N.A.":
            st.warning("Please select a **Member Database** above.")
        elif not project_id or not bucket_name or not dataset_bronze:
            st.error(
                f"Missing `project_id`, `bucket_name`, or `dataset` in `.env` for **{member_db}**."
            )
        else:
            st.caption(
                f"**Source:** `gs://{bucket_name}/bronze/` → **Destination:** `{project_id}.{dataset_bronze}`"
            )

            try:
                storage_client, bq_client = get_gcp_clients(
                    project_id, cred_path
                )

                # 1. List available CSV files in the Bronze folder
                blobs = list(
                    storage_client.list_blobs(
                        bucket_name, prefix="bronze/instacart/"
                    )
                )
                csv_files = [b.name for b in blobs if b.name.endswith(".csv")]

                if not csv_files:
                    st.info(
                        "No CSV files found in `bronze/instacart/`. Upload files in the first sub-tab."
                    )
                else:
                    selected_blob = st.selectbox(
                        "Select a Bronze CSV file to load", csv_files
                    )

                    # Auto-infer table name from folder structure: bronze/instacart/<table>/<file>.csv
                    path_parts = selected_blob.split("/")
                    default_table = (
                        path_parts[2]
                        if len(path_parts) >= 4
                        else "instacart_raw"
                    )

                    col1, col2 = st.columns(2)
                    with col1:
                        target_table = st.text_input(
                            "Target BigQuery Table Name", value=default_table
                        )
                    with col2:
                        write_mode = st.selectbox(
                            "Write Disposition",
                            options=["WRITE_TRUNCATE", "WRITE_APPEND"],
                            help="WRITE_TRUNCATE overwrites the table; WRITE_APPEND adds rows to an existing table.",
                        )

                    if st.button("Load into BigQuery", type="primary"):
                        with st.spinner(
                            f"Running BigQuery Load Job into `{dataset_bronze}.{target_table}`..."
                        ):
                            uri = f"gs://{bucket_name}/{selected_blob}"
                            table_id = (
                                f"{project_id}.{dataset_bronze}.{target_table}"
                            )

                            job_config = bigquery.LoadJobConfig(
                                source_format=bigquery.SourceFormat.CSV,
                                skip_leading_rows=1,  # Skip CSV header row
                                autodetect=True,  # Automatically infer column names & types
                                write_disposition=write_mode,
                                allow_quoted_newlines=True,  # Safe for product names with commas/newlines
                            )

                            # Execute server-side load job
                            load_job = bq_client.load_table_from_uri(
                                uri, table_id, job_config=job_config
                            )
                            load_job.result()  # Wait for the job to complete

                            # Fetch updated table metadata to confirm row count
                            destination_table = bq_client.get_table(table_id)
                            st.success(
                                f"Loaded **{destination_table.num_rows:,}** rows into `{table_id}`!"
                            )

            except Exception as e:
                st.error(f"BigQuery Load Failed: {e}")

    with  tab_Bronze3:
        st.header("Bronze Layer: DBT Expectation Test", anchor=False)

        if member_db == "N.A.":
            st.warning("Please select a **Member Database** above.")
        elif not project_id or not bucket_name or not dataset_bronze:
            st.error(
                f"Missing `project_id`, `bucket_name`, or `dataset` in `.env` for **{member_db}**."
            )
        else:
            st.caption(
                f"**Source:** `{project_id}.{dataset_bronze}`"
            )

            try:
                _, bq_client = get_gcp_clients(project_id, cred_path)

                # Fetch all tables in the selected BigQuery bronze dataset
                dataset_ref = f"{project_id}.{dataset_bronze}"
                tables = list(bq_client.list_tables(dataset_ref))
                table_names = [t.table_id for t in tables]

                if not table_names:
                    st.info(
                        f"No tables found in `{dataset_ref}`. Load a CSV into BigQuery in the previous tab."
                    )
                else:
                    # Include "All Tables" at the top of the dropdown
                    dropdown_options = ["All Tables"] + table_names
                    selected_table = st.selectbox(
                        "Select a Bronze Table",
                        options=dropdown_options,
                        key="bronze_dashboard_table_select",
                    )

                    # Update this path to match your local dbt project folder
                    #DBT_PROJECT_DIR = "./dbt_instacart"
                    #DBT_PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
                    #DBT_PROJECT_DIR = "/home/patss/Module2Project_DataEngineering/application/dbt"
                    DBT_PROJECT_DIR = "./Module2Project_DataEngineering/application/dbt"

                    button_label = (
                        "Run dbt Expectations on ALL Bronze Tables"
                        if selected_table == "All Tables"
                        else f"Run dbt Expectations on `{selected_table}`"
                    )

                    if st.button(button_label, type="primary"):
                        with st.spinner(
                            f"Running dbt expectations for **{selected_table}**..."
                        ):
                            # Pass active member's GCP config dynamically to dbt
                            env = os.environ.copy()
                            env["DBT_GCP_PROJECT"] = project_id
                            env["DBT_BQ_DATASET"] = dataset_bronze
                            if cred_path:
                                env["GOOGLE_APPLICATION_CREDENTIALS"] = cred_path

                            # Target either all tables in the source or the single selected table
                            dbt_selector = (
                                "source:instacart_bronze"
                                if selected_table == "All Tables"
                                else f"source:instacart_bronze.{selected_table}"
                            )

                            cmd = [
                                "dbt",
                                "test",
                                "--select",
                                dbt_selector,
                                "--project-dir",
                                DBT_PROJECT_DIR,
                                "--profiles-dir",
                                DBT_PROJECT_DIR,
                            ]

                            result = subprocess.run(
                                cmd, capture_output=True, text=True, env=env
                            )

                            results_path = os.path.join(
                                DBT_PROJECT_DIR, "target", "run_results.json"
                            )
                            manifest_path = os.path.join(
                                DBT_PROJECT_DIR, "target", "manifest.json"
                            )

                            if os.path.exists(results_path):
                                with open(results_path, "r") as f:
                                    run_results = json.load(f)

                                # Load manifest.json to get human-readable test metadata
                                manifest_nodes = {}
                                if os.path.exists(manifest_path):
                                    with open(manifest_path, "r") as mf:
                                        manifest_nodes = json.load(mf).get("nodes", {})

                                raw_results = run_results.get("results", [])

                                if not raw_results:
                                    st.warning(
                                        f"No dbt tests configured for `{dbt_selector}` in your `schema.yml`."
                                    )
                                else:
                                    test_rows = []
                                    for r in raw_results:
                                        unique_id = r.get("unique_id", "")
                                        node = manifest_nodes.get(unique_id, {})
                                        meta = node.get("test_metadata", {})

                                        # Extract the source table name (e.g., "departments")
                                        attached = node.get("attached_node", "")
                                        table_name = (
                                            attached.split(".")[-1]
                                            if attached
                                            else (
                                                node["sources"][0][-1]
                                                if node.get("sources")
                                                else selected_table
                                            )
                                        )

                                        # 1. Use custom YAML description if provided
                                        custom_desc = node.get("description")
                                        # 2. Otherwise build a readable label from test_metadata
                                        raw_test_name = meta.get("name") or unique_id.split(".")[-2]
                                        col_name = node.get("column_name")
                                        kwargs = meta.get("kwargs", {})

                                        if custom_desc:
                                            display_name = custom_desc
                                        else:
                                            label = raw_test_name.replace("_", " ").title()
                                            target = f"[{col_name}] " if col_name else "[Table] "

                                            # Append relevant arguments (column_type, expression, min/max)
                                            details = []
                                            if "column_type" in kwargs:
                                                details.append(str(kwargs["column_type"]))
                                            if "expression" in kwargs:
                                                details.append(str(kwargs["expression"]).strip())
                                            if "min_value" in kwargs:
                                                details.append(f"min={kwargs['min_value']}")

                                            suffix = f" ({', '.join(details)})" if details else ""
                                            display_name = f"{target}{label}{suffix}"

                                        test_rows.append(
                                            {
                                                "Table": table_name,
                                                "Column": col_name,
                                                "Test / Expectation": display_name,
                                                "Status": r.get("status", "").upper(),
                                                "Failed Rows": r.get("failures", 0),
                                                "Duration (s)": round(
                                                    r.get("execution_time", 0), 2
                                                ),
                                                "Message": r.get("message") or "Passed",
                                            }
                                        )

                                    results_df = pd.DataFrame(test_rows)

                                    # Sort by Table first, then alphabetically by Column name
                                    results_df = results_df.sort_values(
                                        by=["Table", "Column"], ascending=[True, True]
                                    ).reset_index(drop=True)

                                    # KPI Summary Metrics
                                    total_tests = len(results_df)
                                    passed_tests = len(
                                        results_df[results_df["Status"] == "PASS"]
                                    )
                                    failed_tests = total_tests - passed_tests

                                    col1, col2, col3 = st.columns(3)
                                    col1.metric("Total Expectations", total_tests)
                                    col2.metric("Passed", passed_tests)
                                    col3.metric("Failed", failed_tests)

                                    dynamic_col_config = {}
                                    for col in results_df.columns:
                                        max_val_len = results_df[col].astype(str).map(len).max()
                                        max_len = max(max_val_len, len(str(col)))
                                        # ~9 pixels per character + 35px padding (minimum 100px)
                                        col_width = max(100, int(max_len * 9) + 35)
                                        dynamic_col_config[col] = st.column_config.Column(col, width=col_width)

                                    st.dataframe(results_df, width="stretch", hide_index=True, column_config=dynamic_col_config)

                                with st.expander("View Raw dbt CLI Output"):
                                    st.code(result.stdout + "\n" + result.stderr)
                            else:
                                st.error("dbt failed before generating `run_results.json`.")
                                st.code(result.stderr or result.stdout)

            except Exception as e:
                st.error(f"Failed to load Bronze Dashboard: {e}")
    
with tab2:
    
    tab_Silver1, tab_Silver2, tab_Silver3, tab_Silver4 = st.tabs(["Silver Layer: Import Bronze Dataset into Silver Dataset", "Silver Layer: Create Product Missing & Order Products (Prior + Train)", "Silver Layer: Update Product Missing", "Silver Layer: DBT Expectation Test"])
    
    with tab_Silver1:
        st.header("Silver Layer: Import Bronze BQ Dataset to Silver BQ Dataset", anchor=False)
        if member_db == "N.A.":
            st.warning("Please select a **Member Database** above.")
        elif not project_id or not bucket_name or not dataset_bronze or not dataset_silver:
            st.error(
                f"Missing `project_id`, `bucket_name`, or `dataset` in `.env` for **{member_db}**."
            )
        else:
            st.caption(
                f"**Source:** `{project_id}.{dataset_bronze}` → **Destination:** `{project_id}.{dataset_silver}`"
            )

        #DBT_PROJECT_DIR = "/home/patss/Module2Project_DataEngineering/application/dbt"
        DBT_PROJECT_DIR = "./Module2Project_DataEngineering/application/dbt"

        silver_models = ["aisles", "departments", "products", "orders", "order_products__prior", "order_products__train", "All Silver Models"]
        selected_model = st.selectbox(
            "Select Silver Model to Import",
            options=silver_models,
            index=0,
            key="silver_model_select",
        )

        button_label = (
            "Import ALL Silver Models"
            if selected_model == "All Silver Models"
            else f"Import `{selected_model}` into Silver Layer"
        )

        if st.button(button_label, type="primary", key="run_silver_dbt_btn"):
            with st.spinner(f"Running `dbt run` for **{selected_model}**..."):
                try:
                    env = os.environ.copy()
                    env["DBT_GCP_PROJECT"] = project_id
                    env["DBT_BQ_DATASET"] = dataset_bronze
                    env["DBT_BQ_DATASET_SILVER"] = dataset_silver
                    if cred_path:
                        env["GOOGLE_APPLICATION_CREDENTIALS"] = cred_path

                    # Adjust 'silver' if your models are inside a specific subfolder (e.g., models/silver)
                    dbt_selector = (
                        "silver"
                        if selected_model == "All Silver Models"
                        else selected_model
                    )

                    # 'dbt run' executes ONLY the SQL transformations without running schema.yml tests
                    cmd = [
                        "dbt",
                        "run",
                        "--select",
                        dbt_selector,
                        "--project-dir",
                        DBT_PROJECT_DIR,
                        "--profiles-dir",
                        DBT_PROJECT_DIR,
                    ]

                    result = subprocess.run(
                        cmd, capture_output=True, text=True, env=env
                    )

                    if result.returncode == 0:
                        st.success(
                            f"Successfully imported `{selected_model}` into `{dataset_silver}`!"
                        )

                        # Confirm row count directly from the newly created BigQuery table
                        if selected_model != "All Silver Models":
                            _, bq_client = get_gcp_clients(project_id, cred_path)
                            silver_table_id = f"{project_id}.{dataset_silver}.{selected_model}"
                            dest_table = bq_client.get_table(silver_table_id)
                            st.info(
                                f"**`{silver_table_id}`** now contains **{dest_table.num_rows:,}** cleaned rows."
                            )
                    else:
                        st.error(
                            f"`dbt run` failed for `{selected_model}`."
                        )

                    with st.expander("View Raw dbt Run Output", expanded=(result.returncode != 0)):
                        st.code(result.stdout + "\n" + result.stderr)

                except Exception as e:
                    st.error(f"Silver import failed: {e}")

    with tab_Silver2:
        st.header("Silver Layer: Create Product Missing & Order Products (Prior + Train)", anchor=False)
        if member_db == "N.A.":
            st.warning("Please select a **Member Database** above.")
        elif not project_id or not bucket_name or not dataset_bronze or not dataset_silver:
            st.error(
                f"Missing `project_id`, `bucket_name`, or `dataset` in `.env` for **{member_db}**."
            )
        else:
            st.caption(
                f"**Source:** `{project_id}.{dataset_silver}` → **Destination:** `{project_id}.{dataset_silver}`"
            )

        #DBT_PROJECT_DIR = "/home/patss/Module2Project_DataEngineering/application/dbt"
        DBT_PROJECT_DIR = "./Module2Project_DataEngineering/application/dbt"

        derived_models = [
            "products_missing",
            "order_products",
            "Both Derived Silver Tables",
        ]
        selected_derived = st.selectbox(
            "Select Derived Silver Table to Create",
            options=derived_models,
            index=0,
            key="silver_derived_select",
        )

        button_label = (
            "Create BOTH Derived Silver Tables"
            if selected_derived == "Both Derived Silver Tables"
            else f"Create `{selected_derived}` in Silver Layer"
        )

        if "is_running_silver_derived" not in st.session_state:
            st.session_state.is_running_silver_derived = False

        if st.button(button_label, type="primary", key="run_silver_derived_btn", disabled=st.session_state.is_running_silver_derived):
            st.session_state.is_running_silver_derived = True
            try:
                with st.spinner(f"Running `dbt run` for **{selected_derived}**..."):
                    try:
                        env = os.environ.copy()
                        env["DBT_GCP_PROJECT"] = project_id
                        env["DBT_BQ_DATASET"] = dataset_bronze
                        env["DBT_BQ_DATASET_SILVER"] = dataset_silver
                        if cred_path:
                            env["GOOGLE_APPLICATION_CREDENTIALS"] = cred_path

                        dbt_selector = (
                            "products_missing order_products"
                            if selected_derived == "Both Derived Silver Tables"
                            else selected_derived
                        )

                        cmd = [
                            "dbt",
                            "run",
                            "--select",
                            *dbt_selector.split(),
                            "--project-dir",
                            DBT_PROJECT_DIR,
                            "--profiles-dir",
                            DBT_PROJECT_DIR,
                        ]

                        result = subprocess.run(
                            cmd, capture_output=True, text=True, env=env
                        )

                        if result.returncode == 0:
                            st.success(
                                f"Successfully created `{selected_derived}` in `{dataset_silver}`!"
                            )

                            _, bq_client = get_gcp_clients(project_id, cred_path)
                            tables_to_check = (
                                ["products_missing", "order_products"]
                                if selected_derived == "Both Derived Silver Tables"
                                else [selected_derived]
                            )

                            for tbl in tables_to_check:
                                silver_table_id = f"{project_id}.{dataset_silver}.{tbl}"
                                dest_table = bq_client.get_table(silver_table_id)
                                st.info(
                                    f"**`{silver_table_id}`** now contains **{dest_table.num_rows:,}** rows."
                                )
                        else:
                            st.error(
                                f"`dbt run` failed for `{selected_derived}`."
                            )

                        with st.expander("View Raw dbt Run Output", expanded=(result.returncode != 0)):
                            st.code(result.stdout + "\n" + result.stderr)

                    except Exception as e:
                        st.error(f"Silver table creation failed: {e}")
            finally:
                st.session_state.is_running_silver_derived = False

    with tab_Silver3:
        st.header("Silver Layer: Update Missing Products Aisle and Department", anchor=False)

        if member_db == "N.A.":
            st.warning("Please select a **Member Database** above.")
        elif not project_id or not bucket_name or not dataset_bronze or not dataset_silver:
            st.error(
                f"Missing `project_id`, `bucket_name`, or `dataset` in `.env` for **{member_db}**."
            )
        else:
            st.caption(
                f"**Source:** `{project_id}.{dataset_silver}` → **Destination:** `{project_id}.{dataset_silver}`"
            )

        try:
            _, bq_client = get_gcp_clients(project_id, cred_path)
            missing_table_id = f"{project_id}.{dataset_silver}.products_missing"
            aisles_table_id = f"{project_id}.{dataset_silver}.aisles"
            dept_table_id = f"{project_id}.{dataset_silver}.departments"

            # 1. Load reference lookup tables
            aisles_df = bq_client.query(
                f"SELECT aisle_id, aisle FROM `{aisles_table_id}` ORDER BY aisle"
            ).to_dataframe()
            depts_df = bq_client.query(
                f"SELECT department_id, department FROM `{dept_table_id}` ORDER BY department"
            ).to_dataframe()

            aisle_label_to_id = {
                f"{row.aisle_id} - {row.aisle}": int(row.aisle_id)
                for row in aisles_df.itertuples()
            }
            dept_label_to_id = {
                f"{row.department_id} - {row.department}": int(row.department_id)
                for row in depts_df.itertuples()
            }

            # 2. Product Name Search Filter & Pending Toggle
            filter_col1, filter_col2 = st.columns([2, 1])
            with filter_col1:
                search_name = st.text_input(
                    "Filter by Product Name",
                    placeholder="e.g., Coffee, Shampoo, Chocolate...",
                    key="bulk_search_product_name",
                ).strip()
            with filter_col2:
                st.write("")
                st.write("")
                show_only_pending = st.checkbox(
                    "Show only pending rows (not yet updated)",
                    value=True,
                    key="bulk_filter_pending_products",
                )

            # Build parameterized query for product_name
            conditions = []
            query_params = []

            if show_only_pending:
                conditions.append("updated_time IS NULL")

            if search_name:
                conditions.append("LOWER(product_name) LIKE @search_pattern")
                query_params.append(
                    bigquery.ScalarQueryParameter(
                        "search_pattern", "STRING", f"%{search_name.lower()}%"
                    )
                )

            where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
            job_config = bigquery.QueryJobConfig(query_parameters=query_params)

            filtered_df = bq_client.query(
                f"""
                SELECT
                    product_id,
                    product_name,
                    aisle_id,
                    department_id,
                    updated_aisle_id,
                    updated_department_id,
                    updated_time
                FROM `{missing_table_id}`
                {where_clause}
                ORDER BY product_id
                """,
                job_config=job_config,
            ).to_dataframe()

            if filtered_df.empty:
                if search_name:
                    st.warning(f"No matching products found for **'{search_name}'**.")
                else:
                    st.success("All missing products have been updated!")
            else:
                st.info(f"**{len(filtered_df):,}** product(s) matched your current filter.")

                # 3. Single Aisle & Department Selectors to Apply to All Filtered Rows
                assign_col1, assign_col2 = st.columns(2)
                with assign_col1:
                    selected_aisle_label = st.selectbox(
                        "Select Aisle to Apply to All",
                        options=["-- Keep Unchanged --"] + list(aisle_label_to_id.keys()),
                        key="bulk_select_aisle",
                    )
                with assign_col2:
                    selected_dept_label = st.selectbox(
                        "Select Department to Apply to All",
                        options=["-- Keep Unchanged --"] + list(dept_label_to_id.keys()),
                        key="bulk_select_dept",
                    )

                # Preview matching products before applying
                st.dataframe(
                    filtered_df,
                    hide_index=True,
                    use_container_width=True,
                    column_config={
                        "product_id": st.column_config.NumberColumn("Product ID", format="%d"),
                        "product_name": st.column_config.TextColumn("Product Name", width="large"),
                        "aisle_id": st.column_config.NumberColumn("Current Aisle ID", format="%d"),
                        "department_id": st.column_config.NumberColumn("Current Dept ID", format="%d"),
                        "updated_aisle_id": st.column_config.NumberColumn("Updated Aisle ID", format="%d"),
                        "updated_department_id": st.column_config.NumberColumn("Updated Dept ID", format="%d"),
                        "updated_time": st.column_config.DatetimeColumn(
                            "Last Updated",
                            format="YYYY-MM-DD HH:mm:ss",
                        ),
                    },
                )

                # 4. Bulk Apply Button
                if st.button(
                    f"Apply to All {len(filtered_df):,} Filtered Row(s)",
                    type="primary",
                    key="bulk_apply_missing_btn",
                ):
                    new_aisle_id = aisle_label_to_id.get(selected_aisle_label)
                    new_dept_id = dept_label_to_id.get(selected_dept_label)

                    if new_aisle_id is None and new_dept_id is None:
                        st.warning("Please select at least an Aisle or a Department before applying.")
                    else:
                        with st.spinner(f"Updating {len(filtered_df):,} product(s) in BigQuery..."):
                            save_timestamp = datetime.now(timezone.utc)

                            # Preserve existing updated values if one dropdown is left unchanged
                            payload_df = pd.DataFrame({
                                "product_id": filtered_df["product_id"].astype("int64"),
                                "updated_aisle_id": (
                                    pd.Series([new_aisle_id] * len(filtered_df), dtype="Int64")
                                    if new_aisle_id is not None
                                    else filtered_df["updated_aisle_id"].astype("Int64")
                                ),
                                "updated_department_id": (
                                    pd.Series([new_dept_id] * len(filtered_df), dtype="Int64")
                                    if new_dept_id is not None
                                    else filtered_df["updated_department_id"].astype("Int64")
                                ),
                                "updated_time": [save_timestamp] * len(filtered_df),
                            })

                            temp_table_id = f"{project_id}.{dataset_silver}._tmp_products_missing_updates"
                            load_cfg = bigquery.LoadJobConfig(
                                write_disposition="WRITE_TRUNCATE",
                                schema=[
                                    bigquery.SchemaField("product_id", "INT64"),
                                    bigquery.SchemaField("updated_aisle_id", "INT64"),
                                    bigquery.SchemaField("updated_department_id", "INT64"),
                                    bigquery.SchemaField("updated_time", "TIMESTAMP"),
                                ],
                            )
                            bq_client.load_table_from_dataframe(
                                payload_df, temp_table_id, job_config=load_cfg
                            ).result()

                            merge_sql = f"""
                            MERGE `{missing_table_id}` T
                            USING `{temp_table_id}` S
                            ON T.product_id = S.product_id
                            WHEN MATCHED THEN
                                UPDATE SET
                                T.updated_aisle_id = S.updated_aisle_id,
                                T.updated_department_id = S.updated_department_id,
                                T.updated_time = S.updated_time
                            """
                            bq_client.query(merge_sql).result()
                            bq_client.delete_table(temp_table_id, not_found_ok=True)

                            st.success(
                                f"Updated **{len(filtered_df):,}** product(s) at **{save_timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}**!"
                            )
                            st.rerun()

        except Exception as e:
            st.info(
                f"Bulk updater will load once `products_missing`, `aisles`, and `departments` exist in `{dataset_silver}`. ({e})"
            )

    with  tab_Silver4:
        st.header("Silver Layer: DBT Expectation Test", anchor=False)

        if member_db == "N.A.":
            st.warning("Please select a **Member Database** above.")
        elif not project_id or not bucket_name or not dataset_silver:
            st.error(
                f"Missing `project_id`, `bucket_name`, or `dataset` in `.env` for **{member_db}**."
            )
        else:
            st.caption(
                f"**Source:** `{project_id}.{dataset_silver}`"
            )

            try:
                _, bq_client = get_gcp_clients(project_id, cred_path)

                # Fetch all tables in the selected BigQuery silver dataset
                dataset_ref = f"{project_id}.{dataset_silver}"
                tables = list(bq_client.list_tables(dataset_ref))
                table_names = [t.table_id for t in tables]

                if not table_names:
                    st.info(
                        f"No tables found in `{dataset_ref}`. Load a CSV into BigQuery in the previous tab."
                    )
                else:
                    # Include "All Tables" at the top of the dropdown
                    dropdown_options = ["All Tables"] + table_names
                    selected_table = st.selectbox(
                        "Select a Silver Table",
                        options=dropdown_options,
                        key="silver_dashboard_table_select",
                    )

                    # Update this path to match your local dbt project folder
                    #DBT_PROJECT_DIR = "./dbt_instacart"
                    #DBT_PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
                    #DBT_PROJECT_DIR = "/home/patss/Module2Project_DataEngineering/application/dbt"
                    DBT_PROJECT_DIR = "./Module2Project_DataEngineering/application/dbt"

                    button_label = (
                        "Run dbt Expectations on ALL Silver Tables"
                        if selected_table == "All Tables"
                        else f"Run dbt Expectations on `{selected_table}`"
                    )

                    if st.button(button_label, type="primary", key="test_silver_dbt_btn"):
                        with st.spinner(
                            f"Running dbt expectations for **{selected_table}**..."
                        ):
                            # Pass active member's GCP config dynamically to dbt
                            env = os.environ.copy()
                            env["DBT_GCP_PROJECT"] = project_id
                            env["DBT_BQ_DATASET_SILVER"] = dataset_silver
                            if cred_path:
                                env["GOOGLE_APPLICATION_CREDENTIALS"] = cred_path

                            # Target either all tables in the source or the single selected table
                            dbt_selector = (
                                "silver"
                                if selected_table == "All Tables"
                                else selected_table
                            )

                            cmd = [
                                "dbt",
                                "test",
                                "--select",
                                dbt_selector,
                                "--project-dir",
                                DBT_PROJECT_DIR,
                                "--profiles-dir",
                                DBT_PROJECT_DIR,
                            ]

                            result = subprocess.run(
                                cmd, capture_output=True, text=True, env=env
                            )

                            results_path = os.path.join(
                                DBT_PROJECT_DIR, "target", "run_results.json"
                            )
                            manifest_path = os.path.join(
                                DBT_PROJECT_DIR, "target", "manifest.json"
                            )

                            if os.path.exists(results_path):
                                with open(results_path, "r") as f:
                                    run_results = json.load(f)

                                # Load manifest.json to get human-readable test metadata
                                manifest_nodes = {}
                                if os.path.exists(manifest_path):
                                    with open(manifest_path, "r") as mf:
                                        manifest_nodes = json.load(mf).get("nodes", {})

                                raw_results = run_results.get("results", [])

                                if not raw_results:
                                    st.warning(
                                        f"No dbt tests configured for `{dbt_selector}` in your `schema.yml`."
                                    )
                                else:
                                    test_rows = []
                                    for r in raw_results:
                                        unique_id = r.get("unique_id", "")
                                        node = manifest_nodes.get(unique_id, {})
                                        meta = node.get("test_metadata", {})

                                        # Extract the source table name (e.g., "departments")
                                        attached = node.get("attached_node", "")
                                        table_name = (
                                            attached.split(".")[-1]
                                            if attached
                                            else (
                                                node["sources"][0][-1]
                                                if node.get("sources")
                                                else selected_table
                                            )
                                        )

                                        # 1. Use custom YAML description if provided
                                        custom_desc = node.get("description")
                                        # 2. Otherwise build a readable label from test_metadata
                                        raw_test_name = meta.get("name") or unique_id.split(".")[-2]
                                        col_name = node.get("column_name")
                                        kwargs = meta.get("kwargs", {})

                                        if custom_desc:
                                            display_name = custom_desc
                                        else:
                                            label = raw_test_name.replace("_", " ").title()
                                            target = f"[{col_name}] " if col_name else "[Table] "

                                            # Append relevant arguments (column_type, expression, min/max)
                                            details = []
                                            if "column_type" in kwargs:
                                                details.append(str(kwargs["column_type"]))
                                            if "expression" in kwargs:
                                                details.append(str(kwargs["expression"]).strip())
                                            if "min_value" in kwargs:
                                                details.append(f"min={kwargs['min_value']}")

                                            suffix = f" ({', '.join(details)})" if details else ""
                                            display_name = f"{target}{label}{suffix}"

                                        test_rows.append(
                                            {
                                                "Table": table_name,
                                                "Column": col_name,
                                                "Test / Expectation": display_name,
                                                "Status": r.get("status", "").upper(),
                                                "Failed Rows": r.get("failures", 0),
                                                "Duration (s)": round(
                                                    r.get("execution_time", 0), 2
                                                ),
                                                "Message": r.get("message") or "Passed",
                                            }
                                        )

                                    results_df = pd.DataFrame(test_rows)

                                    # Sort by Table first, then alphabetically by Column name
                                    results_df = results_df.sort_values(
                                        by=["Table", "Column"], ascending=[True, True]
                                    ).reset_index(drop=True)

                                    # KPI Summary Metrics
                                    total_tests = len(results_df)
                                    passed_tests = len(
                                        results_df[results_df["Status"] == "PASS"]
                                    )
                                    failed_tests = total_tests - passed_tests

                                    col1, col2, col3 = st.columns(3)
                                    col1.metric("Total Expectations", total_tests)
                                    col2.metric("Passed", passed_tests)
                                    col3.metric("Failed", failed_tests)

                                    dynamic_col_config = {}
                                    for col in results_df.columns:
                                        max_val_len = results_df[col].astype(str).map(len).max()
                                        max_len = max(max_val_len, len(str(col)))
                                        # ~9 pixels per character + 35px padding (minimum 100px)
                                        col_width = max(100, int(max_len * 9) + 35)
                                        dynamic_col_config[col] = st.column_config.Column(col, width=col_width)

                                    st.dataframe(results_df, width="stretch", hide_index=True, column_config=dynamic_col_config)

                                with st.expander("View Raw dbt CLI Output"):
                                    st.code(result.stdout + "\n" + result.stderr)
                            else:
                                st.error("dbt failed before generating `run_results.json`.")
                                st.code(result.stderr or result.stdout)

            except Exception as e:
                st.error(f"Failed to load Bronze Dashboard: {e}")

with tab3:

    tab_Gold1, tab_Gold2, tab_Gold3 = st.tabs(["Gold Layer: Import Silver Dataset to Gold Dataset", "Gold Layer: DBT Expectation Test", "Gold Layer: Instacart Analytics Report Dashboard"])

    with tab_Gold1: 
        st.header("Gold Layer: Build Gold Fact Table from Silver Dataset", anchor=False)

        if member_db == "N.A.":
            st.warning("Please select a **Member Database** above.")
        elif not project_id or not dataset_silver or not dataset_gold:
            st.error(
                f"Missing `project_id`, `dataset_silver`, or `dataset_gold` in `.env` for **{member_db}**."
            )
        else:
            st.caption(
                f"**Source:** `{project_id}.{dataset_silver}` → **Destination:** `{project_id}.{dataset_gold}`"
            )

            #DBT_PROJECT_DIR = "/home/patss/Module2Project_DataEngineering/application/dbt"
            DBT_PROJECT_DIR = "./Module2Project_DataEngineering/application/dbt"

            gold_options = {
                "KPI Summary Tables Only (gold_kpi_category_hourly + gold_kpi_traffic_hourly)": [
                    "gold_kpi_category_hourly",
                    "gold_kpi_traffic_hourly",
                ],
                "KPI Missing Products (gold_kpi_missing_category_products)": [
                    "gold_kpi_missing_category_products",
                ],
                "Product Correlation Table (gold_product_correlation_hourly)": [
                    "gold_product_correlation_hourly",
                ],
                "Product Recovery Table (gold_product_recovery_hourly)": [
                    "gold_product_recovery_hourly",
                ],
                "Market Basket Hourly (gold_market_basket_hourly)": [
                    "gold_market_basket_hourly",
                ],
                "fact_order_products Only": [
                    "fact_order_products",
                ],
                "All Gold Tables (fact_order_products + KPI Summary Tables + KPI Missing Products + Product Correlation)": [
                    "fact_order_products",
                    "gold_kpi_category_hourly",
                    "gold_kpi_traffic_hourly",
                    "gold_kpi_missing_category_products",
                    "gold_product_correlation_hourly",
                    "gold_product_recovery_hourly",
                    "gold_market_basket_hourly",
                ],
            }

            selected_gold_label = st.selectbox(
                "Select Gold Model(s) to Build",
                options=list(gold_options.keys()),
                index=0,
                key="gold_model_select",
            )
            selected_models = gold_options[selected_gold_label]

            if "is_running_gold_build" not in st.session_state:
                st.session_state.is_running_gold_build = False

            if st.button(
                f"Run Selected Gold Build ({len(selected_models)} table{'s' if len(selected_models) > 1 else ''})",
                type="primary",
                key="run_gold_dbt_btn",
                disabled=st.session_state.is_running_gold_build,
            ):
                st.session_state.is_running_gold_build = True
                try:
                    with st.spinner(f"Running `dbt run` for `{', '.join(selected_models)}`..."):
                        try:
                            env = os.environ.copy()
                            env["DBT_GCP_PROJECT"] = project_id
                            env["DBT_BQ_DATASET"] = dataset_bronze
                            env["DBT_BQ_DATASET_SILVER"] = dataset_silver
                            env["DBT_BQ_DATASET_GOLD"] = dataset_gold
                            if cred_path:
                                env["GOOGLE_APPLICATION_CREDENTIALS"] = cred_path

                            cmd = [
                                "dbt",
                                "run",
                                "--select",
                                *selected_models,
                                "--project-dir",
                                DBT_PROJECT_DIR,
                                "--profiles-dir",
                                DBT_PROJECT_DIR,
                            ]

                            result = subprocess.run(
                                cmd, capture_output=True, text=True, env=env
                            )

                            if result.returncode == 0:
                                st.success(
                                    f"Successfully built `{selected_models}` in `{dataset_gold}`!"
                                )

                                _, bq_client = get_gcp_clients(project_id, cred_path)
                                for tbl in selected_models:
                                    gold_table_id = f"{project_id}.{dataset_gold}.{tbl}"
                                    dest_table = bq_client.get_table(gold_table_id)
                                    st.info(
                                        f"**`{gold_table_id}`** now contains **{dest_table.num_rows:,}** rows."
                                    )
                            else:
                                st.error(f"`dbt run` failed for `{', '.join(selected_models)}`.")

                            with st.expander(
                                "View Raw dbt Run Output", expanded=(result.returncode != 0)
                            ):
                                st.code(result.stdout + "\n" + result.stderr)

                        except Exception as e:
                            st.error(f"Gold layer build failed: {e}")
                finally:
                    st.session_state.is_running_gold_build = False

    with tab_Gold2:
        st.header("Gold Layer: DBT Expectation Test", anchor=False)

    with tab_Gold3:
        st.header("Instacart Analytics Report Dashboard", anchor=False)

        if member_db == "N.A.":
            st.warning("Please select a **Member Database** above.")
        elif not project_id or not dataset_gold:
            st.error(
                f"Missing `project_id` or `dataset_gold` in `.env` for **{member_db}**."
            )
        else:
            st.caption(
                f"**Source:** `{project_id}.{dataset_gold}` (`gold_kpi_category_hourly` & `gold_kpi_traffic_hourly`)"
            )

            @st.cache_data(ttl=600)
            def load_gold_kpi_tables(proj_id: str, gold_ds: str, credentials_path: str):
                _, client = get_gcp_clients(proj_id, credentials_path)
                cat_df = client.query(
                    f"""
                    SELECT
                        order_dow,
                        day_name,
                        order_hour_of_day,
                        department,
                        aisle,
                        product_name,
                        item_volume,
                        reorder_volume
                    FROM `{proj_id}.{gold_ds}.gold_kpi_category_hourly`
                    """
                ).to_dataframe()

                traffic_df = client.query(
                    f"""
                    SELECT
                        order_dow,
                        day_name,
                        order_hour_of_day,
                        total_transactions,
                        active_customers,
                        total_items
                    FROM `{proj_id}.{gold_ds}.gold_kpi_traffic_hourly`
                    """
                ).to_dataframe()

                missing_product_df = client.query(
                    f"""
                    SELECT
                        distinct missing_category_products, total_distinct_products, missing_category_pct
                    FROM `{proj_id}.{gold_ds}.gold_kpi_missing_category_products`
                    """
                ).to_dataframe()

                return cat_df, traffic_df, missing_product_df

            try:
                # Optional refresh button to clear cached KPI tables after a new Gold dbt run
                header_col1, header_col2 = st.columns([5, 1])
                with header_col2:
                    if st.button("Refresh Data", key="refresh_gold_kpi_cache_btn"):
                        #load_gold_kpi_tables.clear()
                        st.cache_data.clear()
                        st.rerun()

                with st.spinner("Loading Gold KPI summary tables..."):
                    cat_df, traffic_df, missing_product_df = load_gold_kpi_tables(
                        project_id, dataset_gold, cred_path
                    )

                DAY_LABELS = {
                    0: "0 - Sun",
                    1: "1 - Mon",
                    2: "2 - Tue",
                    3: "3 - Wed",
                    4: "4 - Thu",
                    5: "5 - Fri",
                    6: "6 - Sat",
                }

                # --- Dynamic Filter Sliders ---
                slider_col1, slider_col2 = st.columns(2)
                with slider_col1:
                    dow_range = st.select_slider(
                        "Filter Day of Week (`order_dow`)",
                        options=[0, 1, 2, 3, 4, 5, 6],
                        value=(0, 6),
                        format_func=lambda x: DAY_LABELS[x],
                        key="gold_kpi_dow_slider",
                    )
                with slider_col2:
                    hour_range = st.slider(
                        "Filter Hour of Day (`order_hour_of_day`)",
                        min_value=0,
                        max_value=23,
                        value=(0, 23),
                        format="%02d:00",
                        key="gold_kpi_hour_slider",
                    )

                st.caption(
                    f"Showing metrics for **{DAY_LABELS[dow_range[0]]}** to **{DAY_LABELS[dow_range[1]]}** | **{hour_range[0]:02d}:00** to **{hour_range[1]:02d}:00**"
                )

                # Filter cached DataFrames in memory
                f_cat = cat_df[
                    cat_df["order_dow"].between(dow_range[0], dow_range[1])
                    & cat_df["order_hour_of_day"].between(hour_range[0], hour_range[1])
                ]
                f_traffic = traffic_df[
                    traffic_df["order_dow"].between(dow_range[0], dow_range[1])
                    & traffic_df["order_hour_of_day"].between(hour_range[0], hour_range[1])
                ]

                if f_cat.empty or f_traffic.empty:
                    st.warning("No records found for the selected day and hour range.")
                else:
                    def get_extremes(df: pd.DataFrame, group_col: str, val_col: str = "item_volume"):
                        grouped = (
                            df.groupby(group_col, as_index=False)[val_col]
                            .sum()
                            .sort_values(by=[val_col, group_col], ascending=[False, True])
                        )
                        top_row = grouped.iloc[0]
                        bot_row = grouped.iloc[-1]
                        return (
                            top_row[group_col],
                            int(top_row[val_col]),
                            bot_row[group_col],
                            int(bot_row[val_col]),
                        )

                    # 1. Total Distinct Missing Products
                    if not missing_product_df.empty:
                        missing_row = missing_product_df.iloc[0]
                        total_missing_products = int(missing_row["missing_category_products"])
                        total_distinct_products = int(missing_row["total_distinct_products"])
                        per_missing_products = float(missing_row["missing_category_pct"])
                    else:
                        total_missing_products = 0
                        total_distinct_products = 0
                        per_missing_products = 0.0

                    # 1. Total Transactions & 5. Total Customers
                    total_transactions = int(f_traffic["total_transactions"].sum())
                    total_customers = int(f_traffic["active_customers"].sum())

                    # 2, 3, 4. Product, Department, Aisle Extremes
                    hi_prod, hi_prod_vol, lo_prod, lo_prod_vol = get_extremes(f_cat, "product_name")
                    hi_dept, hi_dept_vol, lo_dept, lo_dept_vol = get_extremes(f_cat, "department")
                    hi_aisle, hi_aisle_vol, lo_aisle, lo_aisle_vol = get_extremes(f_cat, "aisle")

                    # 6 & 7. Day & Hour Extremes
                    hi_day, hi_day_vol, lo_day, lo_day_vol = get_extremes(
                        f_traffic, "day_name", "total_items"
                    )
                    hi_hr, hi_hr_vol, lo_hr, lo_hr_vol = get_extremes(
                        f_traffic, "order_hour_of_day", "total_items"
                    )

                    st.divider()
                    st.subheader("KPI Metrics", anchor=False)
                    # --- KPI Cards: Row 1 (Transactions, Customers, Peak/Low Day, Peak/Low Hour) ---
                    r1_c1, r1_c2, r1_c3, r1_c4 = st.columns(4)
                    r1_c1.metric(
                        label="1. Total Transactions",
                        value=f"{total_transactions:,}",
                    )
                    r1_c2.metric(
                        label="2. Total Customers (Hourly Sum)",
                        value=f"{total_customers:,}",
                    )
                    r1_c3.metric(
                        label="3. Highest vs. Lowest Day",
                        value=f"{hi_day} ({hi_day_vol:,})",
                        delta=f"Lowest: {lo_day} ({lo_day_vol:,})",
                        delta_color="off",
                    )
                    r1_c4.metric(
                        label="4. Highest vs. Lowest Hour",
                        value=f"{int(hi_hr):02d}:00 ({hi_hr_vol:,})",
                        delta=f"Lowest: {int(lo_hr):02d}:00 ({lo_hr_vol:,})",
                        delta_color="off",
                    )

                    st.write("")

                    # --- KPI Cards: Row 2 (Product, Department, Aisle) ---
                    r2_c1, r2_c2, r2_c3, r2_c4 = st.columns(4)
                    r2_c1.metric(
                        label="5. Number of Uncategorised Products",
                        value=f"{per_missing_products:.2f}% ({total_missing_products:,}/{total_distinct_products:,})",
                    )
                    r2_c2.metric(
                        label="6. Highest vs. Lowest Product",
                        value=f"{hi_prod} ({hi_prod_vol:,})",
                        delta=f"Lowest: {lo_prod} ({lo_prod_vol:,})",
                        delta_color="off",
                    )
                    r2_c3.metric(
                        label="7. Highest vs. Lowest Department",
                        value=f"{hi_dept} ({hi_dept_vol:,})",
                        delta=f"Lowest: {lo_dept} ({lo_dept_vol:,})",
                        delta_color="off",
                    )
                    r2_c4.metric(
                        label="8. Highest vs. Lowest Aisle",
                        value=f"{hi_aisle} ({hi_aisle_vol:,})",
                        delta=f"Lowest: {lo_aisle} ({lo_aisle_vol:,})",
                        delta_color="off",
                    )

                    st.divider()

                    # --- Summary Comparison Table for Full Readability ---
                    # st.subheader("KPI Comparison Breakdown", anchor=False)
                    # kpi_summary_df = pd.DataFrame(
                    #     [
                    #         {
                    #             "KPI Metric": "1. Total Transactions",
                    #             "Highest / Value": f"{total_transactions:,} orders",
                    #             "Lowest": "-",
                    #         },
                    #         {
                    #             "KPI Metric": "2. Product Volume",
                    #             "Highest / Value": f"{hi_prod} ({hi_prod_vol:,})",
                    #             "Lowest": f"{lo_prod} ({lo_prod_vol:,})",
                    #         },
                    #         {
                    #             "KPI Metric": "3. Department Volume",
                    #             "Highest / Value": f"{hi_dept} ({hi_dept_vol:,})",
                    #             "Lowest": f"{lo_dept} ({lo_dept_vol:,})",
                    #         },
                    #         {
                    #             "KPI Metric": "4. Aisle Volume",
                    #             "Highest / Value": f"{hi_aisle} ({hi_aisle_vol:,})",
                    #             "Lowest": f"{lo_aisle} ({lo_aisle_vol:,})",
                    #         },
                    #         {
                    #             "KPI Metric": "5. Total Customers",
                    #             "Highest / Value": f"{total_customers:,} customer-hours",
                    #             "Lowest": "-",
                    #         },
                    #         {
                    #             "KPI Metric": "6. Day of Week Volume",
                    #             "Highest / Value": f"{hi_day} ({hi_day_vol:,})",
                    #             "Lowest": f"{lo_day} ({lo_day_vol:,})",
                    #         },
                    #         {
                    #             "KPI Metric": "7. Hour of Day Volume",
                    #             "Highest / Value": f"{int(hi_hr):02d}:00 ({hi_hr_vol:,})",
                    #             "Lowest": f"{int(lo_hr):02d}:00 ({lo_hr_vol:,})",
                    #         },
                    #     ]
                    # )
                    # st.dataframe(
                    #     kpi_summary_df,
                    #     hide_index=True,
                    #     use_container_width=True,
                    # )

                    # Horiztonal Bar Chart
                    # --- Scenario A: Loyalty vs. Volume Quadrant Scatter Graph ---
                    st.subheader("Top 10 Products by Volume (Sunday to Saturday by Daypart)", anchor=False)

                    def map_daypart(hour: int) -> str:
                        if 0 <= hour <= 5:
                            return "Overnight (00:00-05:59)"
                        elif 6 <= hour <= 11:
                            return "Morning (06:00-11:59)"
                        elif 12 <= hour <= 17:
                            return "Afternoon (12:00-17:59)"
                        return "Evening (18:00-23:59)"

                    dayparts = [
                        "Overnight (00:00-05:59)",
                        "Morning (06:00-11:59)",
                        "Afternoon (12:00-17:59)",
                        "Evening (18:00-23:59)",
                    ]

                    # Very light (Overnight), Light (Morning), Medium (Afternoon), Dark (Evening) per day
                    day_shades = {
                        0: ["#fce4ec", "#f4b6c2", "#e05a78", "#8f1d38"],  # Sun
                        1: ["#e3f2fd", "#90caf9", "#3b82c4", "#18416b"],  # Mon
                        2: ["#e8f5e9", "#a5d6a7", "#3ca367", "#185934"],  # Tue
                        3: ["#fff8e1", "#ffe082", "#f59e0b", "#9a5800"],  # Wed
                        4: ["#f3e5f5", "#ce93d8", "#8b5cf6", "#4c1d95"],  # Thu
                        5: ["#e0f7fa", "#80deea", "#06b6d4", "#0e5a6d"],  # Fri
                        6: ["#f1f5f9", "#cbd5e1", "#64748b", "#334155"],  # Sat
                    }

                    top_10_totals = (
                        f_cat.groupby("product_name", as_index=False)["item_volume"]
                        .sum()
                        .sort_values("item_volume", ascending=False)
                        .head(10)
                    )
                    top_10_products = top_10_totals["product_name"].tolist()

                    day_order = [DAY_LABELS[d] for d in range(7)]

                    bar_df = f_cat[f_cat["product_name"].isin(top_10_products)].copy()
                    bar_df["daypart"] = bar_df["order_hour_of_day"].apply(map_daypart)
                    bar_df = (
                        bar_df.groupby(["product_name", "order_dow", "daypart"], as_index=False)[
                            "item_volume"
                        ]
                        .sum()
                    )
                    bar_df["day_label"] = bar_df["order_dow"].map(DAY_LABELS)
                    bar_df["segment"] = bar_df["day_label"] + " | " + bar_df["daypart"]

                    segment_order = []
                    color_map = {}
                    for d in range(7):
                        for idx, dp in enumerate(dayparts):
                            seg_name = f"{DAY_LABELS[d]} | {dp}"
                            segment_order.append(seg_name)
                            color_map[seg_name] = day_shades[d][idx]

                    fig_bar = px.bar(
                        bar_df,
                        x="item_volume",
                        y="product_name",
                        color="segment",
                        orientation="h",
                        barmode="stack",
                        category_orders={
                            "product_name": top_10_products[::-1],
                            "segment": segment_order,
                        },
                        color_discrete_map=color_map,
                        labels={
                            "item_volume": "Item Volume",
                            "product_name": "Product",
                            "segment": "Day & Segment",
                        },
                        custom_data=["day_label", "daypart"],
                    )

                    fig_bar.update_traces(
                        hovertemplate=(
                            "<b>%{y}</b><br>"
                            "%{customdata[0]} — %{customdata[1]}<br>"
                            "Volume: %{x:,}<extra></extra>"
                        )
                    )

                    # Add total volume labels at the right end of each stacked bar
                    for row in top_10_totals.itertuples():
                        fig_bar.add_annotation(
                            x=row.item_volume,
                            y=row.product_name,
                            text=f" {int(row.item_volume):,}",
                            showarrow=False,
                            xanchor="left",
                            yanchor="middle",
                        )

                    max_total = int(top_10_totals["item_volume"].max())

                    fig_bar.update_layout(
                        height=620,
                        xaxis=dict(range=[0, max_total * 1.12]),
                        yaxis=dict(
                            categoryorder="array",
                            categoryarray=top_10_products[::-1],
                        ),
                        legend=dict(
                            # orientation="h",
                            # yanchor="top",
                            # y=-0.14,
                            # xanchor="center",
                            # x=0.5,
                            # traceorder="normal",
                            # font=dict(size=10),
                            # orientation="v",
                            # yanchor="top",
                            # y=1,
                            # xanchor="left",
                            # x=1.02,
                            # traceorder="normal",
                            # entrywidth=0,
                            # itemsizing="constant",
                            # font=dict(size=10),
                            orientation="h",
                            yanchor="top",
                            y=-0.12,
                            xanchor="left",
                            x=0,
                            traceorder="normal",
                            entrywidthmode="fraction",
                            entrywidth=0.24,
                            itemsizing="constant",
                            font=dict(size=10),
                        ),
                    )

                    st.plotly_chart(fig_bar, use_container_width=True)
                    
                    # Scatter Graph
                    st.divider()

                    # --- Scenario B: Loyalty vs. Volume Quadrant Scatter Graph ---
                    st.subheader("Loyalty vs. Volume (Core Staples vs. Niche Matrix)", anchor=False)

                    ctrl_col1, ctrl_col2, ctrl_col3 = st.columns([1, 1, 1])
                    with ctrl_col1:
                        granularity = st.selectbox(
                            "Analyze Level",
                            options=["Department", "Aisle", "Top 100 Products"],
                            index=1,
                            key="quadrant_granularity_select",
                        )
                    with ctrl_col2:
                        use_log_x = st.checkbox(
                            "Log Scale on Volume (X-Axis)",
                            value=True,
                            key="quadrant_log_x_checkbox",
                        )
                    with ctrl_col3:
                        min_items = st.number_input(
                            "Minimum Item Volume Filter",
                            min_value=1,
                            value=10,
                            step=10,
                            key="quadrant_min_vol_input",
                        )

                    group_col_map = {
                        "Department": "department",
                        "Aisle": "aisle",
                        "Top 100 Products": "product_name",
                    }
                    selected_dim = group_col_map[granularity]

                    # Aggregate filtered category data dynamically from f_cat
                    quad_df = (
                        f_cat.groupby(selected_dim, as_index=False)
                        .agg(
                            total_volume=("item_volume", "sum"),
                            total_reorders=("reorder_volume", "sum"),
                        )
                    )
                    quad_df = quad_df[quad_df["total_volume"] >= min_items].copy()

                    if granularity == "Top 100 Products":
                        quad_df = quad_df.sort_values("total_volume", ascending=False).head(100)

                    if len(quad_df) < 2:
                        st.warning("Not enough categories match the current filter to plot quadrants.")
                    else:
                        quad_df["reorder_rate_pct"] = (
                            quad_df["total_reorders"] / quad_df["total_volume"]
                        ) * 100

                        # Compute median thresholds for dynamic quadrant lines
                        med_vol = float(quad_df["total_volume"].median())
                        med_loyalty = float(quad_df["reorder_rate_pct"].median())

                        def assign_quadrant(row):
                            high_vol = row["total_volume"] >= med_vol
                            high_loy = row["reorder_rate_pct"] >= med_loyalty
                            if high_vol and high_loy:
                                return "Core Staples (High Vol, High Loyalty)"
                            elif not high_vol and high_loy:
                                return "Niche Favorites (Low Vol, High Loyalty)"
                            elif high_vol and not high_loy:
                                return "Traffic / Impulse (High Vol, Low Loyalty)"
                            else:
                                return "Long Tail (Low Vol, Low Loyalty)"

                        quad_df["Quadrant"] = quad_df.apply(assign_quadrant, axis=1)

                        fig = px.scatter(
                            quad_df,
                            x="total_volume",
                            y="reorder_rate_pct",
                            color="Quadrant",
                            size="total_volume",
                            size_max=32,
                            hover_name=selected_dim,
                            hover_data={
                                "total_volume": ":,",
                                "total_reorders": ":,",
                                "reorder_rate_pct": ":.1f",
                                "Quadrant": False,
                            },
                            labels={
                                "total_volume": "Item Volume (Selected Window)",
                                "reorder_rate_pct": "Reorder Loyalty Rate (%)",
                            },
                            log_x=use_log_x,
                            color_discrete_map={
                                "Core Staples (High Vol, High Loyalty)": "#1f77b4",
                                "Niche Favorites (Low Vol, High Loyalty)": "#2ca02c",
                                "Traffic / Impulse (High Vol, Low Loyalty)": "#ff7f0e",
                                "Long Tail (Low Vol, Low Loyalty)": "#7f7f7f",
                            },
                        )

                        # Add dashed median lines to form the 4 quadrants
                        fig.add_vline(
                            x=med_vol,
                            line_dash="dash",
                            line_color="gray",
                            annotation_text=f"Median Vol: {med_vol:,.0f}",
                            annotation_position="top right",
                        )
                        fig.add_hline(
                            y=med_loyalty,
                            line_dash="dash",
                            line_color="gray",
                            annotation_text=f"Median Loyalty: {med_loyalty:.1f}%",
                            annotation_position="bottom right",
                        )

                        fig.update_layout(
                            height=550,
                            legend=dict(
                                orientation="h",
                                yanchor="bottom",
                                y=1.02,
                                xanchor="right",
                                x=1,
                            ),
                        )

                        st.plotly_chart(fig, use_container_width=True)

                    st.divider()
                
                    # --- Scenario C: Product Recovery Quadrant Scatter & Action Bar Chart ---
                    # st.subheader("Lowest-Product Sales Booster (Market Basket Recovery)", anchor=False)

                    # @st.cache_data(ttl=600)
                    # def fetch_product_recovery(
                    #     proj_id: str,
                    #     gold_ds: str,
                    #     credentials_path: str,
                    #     dow_start: int,
                    #     dow_end: int,
                    #     hour_start: int,
                    #     hour_end: int,
                    #     total_tx: int,
                    #     min_co_occur: int = 2,
                    # ):
                    #     _, client = get_gcp_clients(proj_id, credentials_path)
                    #     query = f"""
                    #     WITH filtered_pairs AS (
                    #         SELECT
                    #             target_product_name,
                    #             target_aisle,
                    #             target_department,
                    #             anchor_product_name,
                    #             anchor_aisle,
                    #             anchor_department,
                    #             SUM(co_occurrence_count) AS total_co_occurrence
                    #         FROM `{proj_id}.{gold_ds}.gold_product_recovery_hourly`
                    #         WHERE order_dow BETWEEN @dow_start AND @dow_end
                    #           AND order_hour_of_day BETWEEN @hour_start AND @hour_end
                    #         GROUP BY 1, 2, 3, 4, 5, 6
                    #         HAVING total_co_occurrence >= @min_co_occur
                    #     ),
                    #     window_product_vol AS (
                    #         SELECT
                    #             product_name,
                    #             SUM(item_volume) AS product_orders
                    #         FROM `{proj_id}.{gold_ds}.gold_kpi_category_hourly`
                    #         WHERE order_dow BETWEEN @dow_start AND @dow_end
                    #           AND order_hour_of_day BETWEEN @hour_start AND @hour_end
                    #         GROUP BY 1
                    #     ),
                    #     joined_metrics AS (
                    #         SELECT
                    #             p.target_product_name,
                    #             p.target_aisle,
                    #             p.target_department,
                    #             COALESCE(tv.product_orders, p.total_co_occurrence) AS target_orders,
                    #             p.anchor_product_name,
                    #             p.anchor_aisle,
                    #             p.anchor_department,
                    #             av.product_orders AS anchor_orders,
                    #             p.total_co_occurrence AS co_occurrence_count
                    #         FROM filtered_pairs p
                    #         INNER JOIN window_product_vol av
                    #             ON p.anchor_product_name = av.product_name
                    #         LEFT JOIN window_product_vol tv
                    #             ON p.target_product_name = tv.product_name
                    #         WHERE av.product_orders > 0
                    #     )
                    #     SELECT
                    #         target_product_name,
                    #         target_aisle,
                    #         target_department,
                    #         target_orders,
                    #         anchor_product_name,
                    #         anchor_aisle,
                    #         anchor_department,
                    #         anchor_orders,
                    #         co_occurrence_count,
                    #         ROUND(
                    #             SAFE_DIVIDE(co_occurrence_count, anchor_orders) * 100,
                    #             3
                    #         ) AS confidence_pct,
                    #         ROUND(
                    #             SAFE_DIVIDE(
                    #                 co_occurrence_count * @total_tx,
                    #                 anchor_orders * target_orders
                    #             ),
                    #             2
                    #         ) AS lift
                    #     FROM joined_metrics
                    #     """
                    #     job_config = bigquery.QueryJobConfig(
                    #         query_parameters=[
                    #             bigquery.ScalarQueryParameter("dow_start", "INT64", int(dow_start)),
                    #             bigquery.ScalarQueryParameter("dow_end", "INT64", int(dow_end)),
                    #             bigquery.ScalarQueryParameter("hour_start", "INT64", int(hour_start)),
                    #             bigquery.ScalarQueryParameter("hour_end", "INT64", int(hour_end)),
                    #             bigquery.ScalarQueryParameter("total_tx", "INT64", int(total_tx)),
                    #             bigquery.ScalarQueryParameter("min_co_occur", "INT64", int(min_co_occur)),
                    #         ]
                    #     )
                    #     return client.query(query, job_config=job_config).to_dataframe()

                    # try:
                    #     min_co_occur = st.number_input(
                    #         "Minimum Co-Occurrence Orders",
                    #         min_value=1,
                    #         value=2,
                    #         step=1,
                    #         key="recovery_min_co_occur_input",
                    #     )

                    #     df_recovery = fetch_product_recovery(
                    #         project_id,
                    #         dataset_gold,
                    #         cred_path,
                    #         dow_range[0],
                    #         dow_range[1],
                    #         hour_range[0],
                    #         hour_range[1],
                    #         total_transactions,
                    #         min_co_occur,
                    #     )

                    #     if df_recovery.empty:
                    #         st.warning(
                    #             "No slow-moving product pairs met the co-occurrence threshold in this Day/Hour window. Try lowering Minimum Co-Occurrence Orders to 1 or widening your slider range."
                    #         )
                    #     else:
                    #         # Calculate Opportunity Score: balances Lift affinity with high Anchor traffic
                    #         df_recovery["opportunity_score"] = (
                    #             df_recovery["lift"]
                    #             * df_recovery["anchor_orders"]
                    #             .clip(lower=1)
                    #             .apply(lambda x: float(pd.Series([x]).pipe(lambda s: __import__("numpy").log(s)).iloc[0]))
                    #         ).round(2)

                    #         # Controls: Select a specific Slow-Moving product or view all + Log Scale + Positive Lift toggle
                    #         rec_col1, rec_col2, rec_col3 = st.columns([2, 1, 1])
                    #         all_label = "All Slow-Moving Products (20–200 Orders)"
                    #         target_options = [all_label] + sorted(
                    #             df_recovery["target_product_name"].unique().tolist()
                    #         )
                    #         with rec_col1:
                    #             selected_target = st.selectbox(
                    #                 "Select Slow-Moving Product to Boost",
                    #                 options=target_options,
                    #                 index=0,
                    #                 key="recovery_target_product_select",
                    #             )
                    #         with rec_col2:
                    #             st.write("")
                    #             st.write("")
                    #             rec_log_x = st.checkbox(
                    #                 "Log Scale on Companion Orders",
                    #                 value=True,
                    #                 key="recovery_log_x_checkbox",
                    #             )
                    #         with rec_col3:
                    #             st.write("")
                    #             st.write("")
                    #             rec_pos_lift = st.checkbox(
                    #                 "True Affinity Only (Lift > 1.0)",
                    #                 value=True,
                    #                 key="recovery_pos_lift_checkbox",
                    #             )

                    #         rec_plot_df = (
                    #             df_recovery
                    #             if selected_target == all_label
                    #             else df_recovery[df_recovery["target_product_name"] == selected_target]
                    #         ).copy()

                    #         if rec_pos_lift:
                    #             rec_plot_df = rec_plot_df[rec_plot_df["lift"] > 1.0].copy()

                    #         if rec_plot_df.empty:
                    #             st.warning("No companion pairs match the current filter selection.")
                    #         else:
                    #             med_companion_orders = float(rec_plot_df["anchor_orders"].median())

                    #             # 1. Quadrant Scatter Plot (Companion Traffic vs. Lift)
                    #             fig_rec_scatter = px.scatter(
                    #                 rec_plot_df,
                    #                 x="anchor_orders",
                    #                 y="lift",
                    #                 size="confidence_pct",
                    #                 size_max=30,
                    #                 color="anchor_department",
                    #                 log_x=rec_log_x,
                    #                 hover_name="target_product_name",
                    #                 hover_data={
                    #                     "anchor_product_name": True,
                    #                     "anchor_aisle": True,
                    #                     "target_orders": ":,",
                    #                     "anchor_orders": ":,",
                    #                     "co_occurrence_count": ":,",
                    #                     "confidence_pct": ":.3f",
                    #                     "lift": ":.2f",
                    #                     "opportunity_score": ":.2f",
                    #                 },
                    #                 title=f"Piggyback Recovery Matrix: Companion Traffic vs. Lift ({selected_target})",
                    #                 labels={
                    #                     "anchor_orders": "Companion (Anchor) Product Orders",
                    #                     "lift": "Lift Score (>1.0 = True Affinity)",
                    #                     "anchor_department": "Companion Department",
                    #                     "confidence_pct": "Conversion Rate (%)",
                    #                 },
                    #             )
                    #             fig_rec_scatter.add_hline(
                    #                 y=1.0,
                    #                 line_dash="dash",
                    #                 line_color="red",
                    #                 annotation_text="Random Chance (Lift = 1.0)",
                    #                 annotation_position="bottom right",
                    #             )
                    #             fig_rec_scatter.add_vline(
                    #                 x=med_companion_orders,
                    #                 line_dash="dot",
                    #                 line_color="gray",
                    #                 annotation_text=f"Median Companion Orders: {med_companion_orders:,.0f}",
                    #                 annotation_position="top right",
                    #             )
                    #             fig_rec_scatter.update_layout(height=560)
                    #             st.plotly_chart(fig_rec_scatter, use_container_width=True)
                    #             # 2. Action Chart: Top 10 High-Traffic Companion Products to Bundle With
                    #             top_companions = (
                    #                 rec_plot_df.sort_values("opportunity_score", ascending=False)
                    #                 .head(10)
                    #                 .copy()
                    #             )
                    #             top_companions["pair_label"] = (
                    #                 top_companions["anchor_product_name"]
                    #                 + "  →  "
                    #                 + top_companions["target_product_name"]
                    #             )
                    #             fig_rec_bar = px.bar(
                    #                 top_companions.sort_values("opportunity_score", ascending=True),
                    #                 x="opportunity_score",
                    #                 y="pair_label" if selected_target == all_label else "anchor_product_name",
                    #                 color="lift",
                    #                 orientation="h",
                    #                 text="co_occurrence_count",
                    #                 hover_data={
                    #                     "target_product_name": True,
                    #                     "anchor_product_name": True,
                    #                     "anchor_orders": ":,",
                    #                     "co_occurrence_count": ":,",
                    #                     "confidence_pct": ":.3f",
                    #                     "lift": ":.2f",
                    #                 },
                    #                 title=f"Top 10 Companion Bundles to Boost Sales ({selected_target})",
                    #                 labels={
                    #                     "opportunity_score": "Recovery Opportunity Score (Lift × ln Anchor Orders)",
                    #                     "pair_label": "Companion → Target Bundle",
                    #                     "anchor_product_name": "Companion Product",
                    #                     "lift": "Lift",
                    #                 },
                    #             )
                    #             fig_rec_bar.update_traces(texttemplate="Co-orders: %{text:,}", textposition="outside")
                    #             fig_rec_bar.update_layout(height=460)
                    #             st.plotly_chart(fig_rec_bar, use_container_width=True)

                    # except Exception as rec_err:
                    #     st.info(
                    #         f"Please build gold_product_recovery_hourly in the first Gold tab to view this chart. ({rec_err})"
                    #     )

                    # st.divider()

                    # # --- Scenario D: Segmented Market Basket Opportunity Matrix (Top 10% -> Bottom 50%) ---
                    # st.subheader("Market Basket Opportunity Matrix (Top 10% High Drivers vs. Bottom 50% Low Products)", anchor=False)

                    # @st.cache_data(ttl=600)
                    # def load_market_basket_segmented(proj_id: str, gold_ds: str, credentials_path: str):
                    #     _, client = get_gcp_clients(proj_id, credentials_path)
                    #     return client.query(
                    #         f"""
                    #         SELECT
                    #             day_segment,
                    #             time_segment,
                    #             high_basket_product,
                    #             high_basket_dept,
                    #             high_product_orders,
                    #             low_basket_product,
                    #             low_basket_dept,
                    #             low_product_orders,
                    #             bought_together_orders,
                    #             pair_support,
                    #             confidence_high_to_low,
                    #             lift
                    #         FROM `{proj_id}.{gold_ds}.gold_market_basket_segmented`
                    #         """
                    #     ).to_dataframe()

                    # try:
                    #     mb_df = load_market_basket_segmented(project_id, dataset_gold, cred_path)

                    #     if mb_df.empty:
                    #         st.warning("No records found in `gold_market_basket_segmented`.")
                    #     else:
                    #         # 1. Map top global sliders (dow_range & hour_range) to SQL bucket names
                    #         selected_days_list = list(range(dow_range[0], dow_range[1] + 1))
                    #         active_day_segments = set()
                    #         if any(d in (0, 6) for d in selected_days_list):
                    #             active_day_segments.add("Weekend")
                    #         if any(d in (1, 2, 3, 4, 5) for d in selected_days_list):
                    #             active_day_segments.add("Weekday")

                    #         selected_hours_list = list(range(hour_range[0], hour_range[1] + 1))
                    #         active_time_segments = set()
                    #         if any(0 <= h <= 5 for h in selected_hours_list):
                    #             active_time_segments.add("Late Night (00-05)")
                    #         if any(6 <= h <= 11 for h in selected_hours_list):
                    #             active_time_segments.add("Morning (06-11)")
                    #         if any(12 <= h <= 17 for h in selected_hours_list):
                    #             active_time_segments.add("Afternoon (12-17)")
                    #         if any(18 <= h <= 23 for h in selected_hours_list):
                    #             active_time_segments.add("Evening (18-23)")

                    #         # 2. Only keep the Co-occurrence slider & Driver Product filter
                    #         mb_c1, mb_c2 = st.columns([1, 2])
                    #         with mb_c1:
                    #             max_co = int(mb_df["bought_together_orders"].max())
                    #             mb_min_orders = st.slider(
                    #                 "Min. Bought Together Orders",
                    #                 min_value=5,
                    #                 max_value=max(10, min(max_co, 500)),
                    #                 value=min(15, max_co),
                    #                 key="mb_seg_min_orders_slider",
                    #             )

                    #         # Filter using the mapped global slider buckets
                    #         mb_filtered = mb_df[
                    #             (mb_df["day_segment"].isin(active_day_segments))
                    #             & (mb_df["time_segment"].isin(active_time_segments))
                    #             & (mb_df["bought_together_orders"] >= mb_min_orders)
                    #         ].copy()

                    #         with mb_c2:
                    #             driver_options = ["All High-Basket Drivers (Top 10%)"] + sorted(
                    #                 mb_filtered["high_basket_product"].unique().tolist()
                    #             )
                    #             selected_driver = st.selectbox(
                    #                 "Filter by Specific High-Basket Driver Product (Optional)",
                    #                 options=driver_options,
                    #                 index=0,
                    #                 key="mb_seg_driver_select",
                    #             )

                    #         if selected_driver != "All High-Basket Drivers (Top 10%)":
                    #             mb_filtered = mb_filtered[
                    #                 mb_filtered["high_basket_product"] == selected_driver
                    #             ].copy()

                    #         if mb_filtered.empty:
                    #             st.warning(
                    #                 "No product pairs match the selected slider range and order threshold. Try lowering the slider."
                    #             )
                    #         else:
                    #             mb_filtered["product_pair"] = (
                    #                 mb_filtered["high_basket_product"]
                    #                 + "  ➔  "
                    #                 + mb_filtered["low_basket_product"]
                    #                 + " (" + mb_filtered["day_segment"] + " | " + mb_filtered["time_segment"] + ")"
                    #             )

                    #             fig_mb = px.scatter(
                    #                 mb_filtered,
                    #                 x="confidence_high_to_low",
                    #                 y="lift",
                    #                 size="bought_together_orders",
                    #                 color="low_basket_dept",
                    #                 hover_name="product_pair",
                    #                 hover_data={
                    #                     "day_segment": True,
                    #                     "time_segment": True,
                    #                     "high_basket_dept": True,
                    #                     "low_basket_dept": True,
                    #                     "bought_together_orders": ":,",
                    #                     "confidence_high_to_low": ":.2%",
                    #                     "lift": ":.2f",
                    #                     "pair_support": ":.4%",
                    #                 },
                    #                 labels={
                    #                     "confidence_high_to_low": "Confidence (Conversion Rate from High Item)",
                    #                     "lift": "Lift (Correlation Strength)",
                    #                     "low_basket_dept": "Target Low-Basket Dept",
                    #                     "bought_together_orders": "Co-Occurrences",
                    #                 },
                    #                 size_max=40,
                    #                 opacity=0.75,
                    #                 height=600,
                    #                 title=f"High-to-Low Basket Drivers ({', '.join(sorted(active_day_segments))} | {', '.join(sorted(active_time_segments))})",
                    #             )

                    #             fig_mb.add_hline(
                    #                 y=1.0,
                    #                 line_dash="dash",
                    #                 line_color="gray",
                    #                 annotation_text="Baseline (Lift = 1.0 | No Correlation)",
                    #                 annotation_position="bottom right",
                    #             )

                    #             fig_mb.update_layout(
                    #                 xaxis_tickformat=".1%",
                    #                 legend=dict(
                    #                     orientation="h",
                    #                     yanchor="top",
                    #                     y=-0.15,
                    #                     xanchor="left",
                    #                     x=0,
                    #                 ),
                    #             )

                    #             st.plotly_chart(fig_mb, use_container_width=True)

                                # with st.expander("View Top 20 Segmented Pairs Data Table"):
                                #     st.dataframe(
                                #         mb_filtered.sort_values(
                                #             by=["lift", "bought_together_orders"], ascending=False
                                #         ).head(20)[
                                #             [
                                #                 "day_segment",
                                #                 "time_segment",
                                #                 "high_basket_product",
                                #                 "low_basket_product",
                                #                 "low_basket_dept",
                                #                 "bought_together_orders",
                                #                 "confidence_high_to_low",
                                #                 "lift",
                                #             ]
                                #         ],
                                #         hide_index=True,
                                #         use_container_width=True,
                                #     )

                    # except Exception as mb_err:
                    #     st.info(
                    #         f"Please build `gold_market_basket_segmented` in the first Gold tab to view this chart. ({mb_err})"
                    #     )

                    st.divider()

                    # --- Scenario C: Dynamic Overall Market Basket Quadrant Matrix ---
                    st.subheader("Cross-Sell Lift Matrix (Top 10% Drivers vs. Bottom 50% Items)", anchor=False)
                    #st.subheader("Product Bundling & Cross-Sell Opportunities", anchor=False)

                    @st.cache_data(ttl=600)
                    def fetch_market_basket_window(
                        proj_id: str,
                        gold_ds: str,
                        credentials_path: str,
                        dow_start: int,
                        dow_end: int,
                        hour_start: int,
                        hour_end: int,
                        total_tx: int,
                        min_orders: int,
                    ):
                        _, client = get_gcp_clients(proj_id, credentials_path)
                        query = f"""
                        WITH window_pairs AS (
                            SELECT
                                high_basket_product,
                                high_basket_dept,
                                low_basket_product,
                                low_basket_dept,
                                SUM(bought_together_orders) AS bought_together_orders
                            FROM `{proj_id}.{gold_ds}.gold_market_basket_hourly`
                            WHERE order_dow BETWEEN @dow_start AND @dow_end
                              AND order_hour_of_day BETWEEN @hour_start AND @hour_end
                            GROUP BY 1, 2, 3, 4
                            HAVING bought_together_orders >= @min_orders
                        ),
                        window_product_vol AS (
                            SELECT
                                product_name,
                                SUM(item_volume) AS product_orders
                            FROM `{proj_id}.{gold_ds}.gold_kpi_category_hourly`
                            WHERE order_dow BETWEEN @dow_start AND @dow_end
                              AND order_hour_of_day BETWEEN @hour_start AND @hour_end
                            GROUP BY 1
                        )
                        SELECT
                            wp.high_basket_product,
                            wp.high_basket_dept,
                            hv.product_orders AS high_product_orders,
                            wp.low_basket_product,
                            wp.low_basket_dept,
                            lv.product_orders AS low_product_orders,
                            wp.bought_together_orders,
                            ROUND(SAFE_DIVIDE(wp.bought_together_orders, @total_tx), 6) AS pair_support,
                            ROUND(SAFE_DIVIDE(wp.bought_together_orders, hv.product_orders), 4) AS confidence_high_to_low,
                            ROUND(
                                SAFE_DIVIDE(
                                    SAFE_DIVIDE(wp.bought_together_orders, hv.product_orders),
                                    SAFE_DIVIDE(lv.product_orders, @total_tx)
                                ),
                                2
                            ) AS lift
                        FROM window_pairs wp
                        INNER JOIN window_product_vol hv
                            ON wp.high_basket_product = hv.product_name
                        INNER JOIN window_product_vol lv
                            ON wp.low_basket_product = lv.product_name
                        WHERE hv.product_orders > 0
                          AND lv.product_orders > 0
                        """
                        job_config = bigquery.QueryJobConfig(
                            query_parameters=[
                                bigquery.ScalarQueryParameter("dow_start", "INT64", int(dow_start)),
                                bigquery.ScalarQueryParameter("dow_end", "INT64", int(dow_end)),
                                bigquery.ScalarQueryParameter("hour_start", "INT64", int(hour_start)),
                                bigquery.ScalarQueryParameter("hour_end", "INT64", int(hour_end)),
                                bigquery.ScalarQueryParameter("total_tx", "INT64", int(total_tx)),
                                bigquery.ScalarQueryParameter("min_orders", "INT64", int(min_orders)),
                            ]
                        )
                        return client.query(query, job_config=job_config).to_dataframe()

                    try:
                        mb_c1, mb_c2 = st.columns([1, 2])
                        with mb_c1:
                            mb_min_orders = st.slider(
                                "Min. Bought Together Orders",
                                min_value=5,
                                max_value=500,
                                value=15,
                                step=5,
                                key="mb_window_min_orders_slider",
                            )

                        mb_filtered = fetch_market_basket_window(
                            project_id,
                            dataset_gold,
                            cred_path,
                            dow_range[0],
                            dow_range[1],
                            hour_range[0],
                            hour_range[1],
                            total_transactions,
                            mb_min_orders,
                        )

                        if not mb_filtered.empty:
                            mb_filtered = mb_filtered[
                                mb_filtered["high_basket_product"].str.strip().str.lower()
                                != mb_filtered["low_basket_product"].str.strip().str.lower()
                            ].copy()

                        if mb_filtered.empty:
                            st.warning(
                                "No product pairs match the selected slider window and order threshold. Try lowering the slider."
                            )
                        else:
                            with mb_c2:
                                driver_options = ["All High-Basket Drivers (Top 10%)"] + sorted(
                                    mb_filtered["high_basket_product"].unique().tolist()
                                )
                                selected_driver = st.selectbox(
                                    "Filter by Specific High-Basket Driver Product (Optional)",
                                    options=driver_options,
                                    index=0,
                                    key="mb_window_driver_select",
                                )

                            if selected_driver != "All High-Basket Drivers (Top 10%)":
                                mb_filtered = mb_filtered[
                                    mb_filtered["high_basket_product"] == selected_driver
                                ].copy()

                            if mb_filtered.empty:
                                st.warning("No pairs found for the selected driver product.")
                            else:
                                mb_filtered["product_pair"] = (
                                    mb_filtered["high_basket_product"]
                                    + "  ➔  "
                                    + mb_filtered["low_basket_product"]
                                )
                                med_confidence = float(mb_filtered["confidence_high_to_low"].median())

                                fig_mb = px.scatter(
                                    mb_filtered,
                                    x="confidence_high_to_low",
                                    y="lift",
                                    size="bought_together_orders",
                                    color="low_basket_dept",
                                    hover_name="product_pair",
                                    hover_data={
                                        "high_basket_dept": True,
                                        "low_basket_dept": True,
                                        "high_product_orders": ":,",
                                        "low_product_orders": ":,",
                                        "bought_together_orders": ":,",
                                        "confidence_high_to_low": ":.2%",
                                        "lift": ":.2f",
                                        "pair_support": ":.4%",
                                    },
                                    labels={
                                        "confidence_high_to_low": "Confidence (Conversion Rate from High Item)",
                                        "lift": "Lift (Correlation Strength)",
                                        "low_basket_dept": "Target Low-Basket Dept",
                                        "bought_together_orders": "Co-Occurrences",
                                    },
                                    size_max=40,
                                    opacity=0.75,
                                    height=600,
                                    title=f"High-to-Low Basket Quadrant Matrix ({DAY_LABELS[dow_range[0]]}–{DAY_LABELS[dow_range[1]]} | {hour_range[0]:02d}:00–{hour_range[1]:02d}:00)",
                                )

                                fig_mb.add_hline(
                                    y=1.0,
                                    line_dash="dash",
                                    line_color="red",
                                    annotation_text="Baseline (Lift = 1.0 | No Correlation)",
                                    annotation_position="bottom right",
                                )

                                fig_mb.add_vline(
                                    x=med_confidence,
                                    line_dash="dot",
                                    line_color="gray",
                                    annotation_text=f"Median Confidence: {med_confidence:.2%}",
                                    annotation_position="top right",
                                )

                                fig_mb.update_layout(
                                    xaxis_tickformat=".1%",
                                    legend=dict(
                                        orientation="h",
                                        yanchor="top",
                                        y=-0.15,
                                        xanchor="left",
                                        x=0,
                                    ),
                                )
                                st.plotly_chart(fig_mb, use_container_width=True)

                                # --- Diverging Volume Comparison: High Driver (+) vs. Low Target (-) ---
                                div_c1, div_c2, div_c3 = st.columns([2, 1, 1])
                                with div_c1:
                                    rank_metric = st.selectbox(
                                        "Rank Top Pairs By",
                                        options=[
                                            "Lift (Correlation Strength)",
                                            "Bought Together Orders",
                                            "Confidence (Conversion Rate)",
                                        ],
                                        index=0,
                                        key="mb_div_rank_select",
                                    )
                                with div_c2:
                                    top_n_pairs = st.slider(
                                        "Number of Pairs to Show",
                                        min_value=5,
                                        max_value=25,
                                        value=15,
                                        key="mb_div_top_n_slider",
                                    )
                                with div_c3:
                                    st.write("")
                                    st.write("")
                                    use_div_log = st.checkbox(
                                        "Log Scale (Balance Large Drivers)",
                                        value=(selected_driver == "All High-Basket Drivers (Top 10%)"),
                                        key="mb_div_log_checkbox",
                                    )

                                sort_col_map = {
                                    "Lift (Correlation Strength)": ["lift", "bought_together_orders"],
                                    "Bought Together Orders": ["bought_together_orders", "lift"],
                                    "Confidence (Conversion Rate)": ["confidence_high_to_low", "bought_together_orders"],
                                }

                                top_pairs_vol = (
                                    mb_filtered.sort_values(
                                        by=sort_col_map[rank_metric],
                                        ascending=[False, False],
                                    )
                                    .head(top_n_pairs)
                                    .iloc[::-1]  # Reverse so #1 pair appears at the top
                                    .copy()
                                )

                                # Compute plotted bar lengths (log10 compresses extreme gaps like Banana vs. niche items)
                                if use_div_log:
                                    x_low = -np.log10(top_pairs_vol["low_product_orders"].clip(lower=1))
                                    x_high = np.log10(top_pairs_vol["high_product_orders"].clip(lower=1))
                                else:
                                    x_low = -top_pairs_vol["low_product_orders"]
                                    x_high = top_pairs_vol["high_product_orders"]

                                fig_vol_div = go.Figure()

                                # Negative side (Left): Target Low-Basket Product Orders
                                fig_vol_div.add_trace(
                                    go.Bar(
                                        y=top_pairs_vol["product_pair"],
                                        x=x_low,
                                        name="Low Product Orders (Target)",
                                        orientation="h",
                                        marker_color="#ef4444",  # Red (Negative)
                                        customdata=top_pairs_vol[
                                            ["low_basket_product", "low_product_orders", "bought_together_orders", "lift"]
                                        ],
                                        hovertemplate=(
                                            "<b>Target Low Product:</b> %{customdata[0]}<br>"
                                            "Standalone Orders: %{customdata[1]:,}<br>"
                                            "Bought Together: %{customdata[2]:,} (Lift: %{customdata[3]:.2f})<extra></extra>"
                                        ),
                                        text=top_pairs_vol["low_product_orders"].apply(lambda v: f"{int(v):,}"),
                                        textposition="outside",
                                    )
                                )

                                # Positive side (Right): High-Basket Driver Product Orders
                                fig_vol_div.add_trace(
                                    go.Bar(
                                        y=top_pairs_vol["product_pair"],
                                        x=x_high,
                                        name="High Product Orders (Driver)",
                                        orientation="h",
                                        marker_color="#10b981",  # Green (Positive)
                                        customdata=top_pairs_vol[
                                            ["high_basket_product", "high_product_orders", "bought_together_orders", "lift"]
                                        ],
                                        hovertemplate=(
                                            "<b>High Driver Product:</b> %{customdata[0]}<br>"
                                            "Standalone Orders: %{customdata[1]:,}<br>"
                                            "Bought Together: %{customdata[2]:,} (Lift: %{customdata[3]:.2f})<extra></extra>"
                                        ),
                                        text=top_pairs_vol["high_product_orders"].apply(lambda v: f"{int(v):,}"),
                                        textposition="outside",
                                    )
                                )

                                max_x = max(float(np.abs(x_low).max()), float(np.abs(x_high).max()))

                                fig_vol_div.update_layout(
                                    title=f"Standalone Order Volume Contrast: {selected_driver}",
                                    barmode="relative",
                                    height=max(340, len(top_pairs_vol) * 38 + 150),
                                    xaxis=dict(
                                        title="Order Volume — Left: Low Target (-) | Right: High Driver (+)"
                                        + (" [Log10 Scale]" if use_div_log else ""),
                                        range=[-max_x * 1.25, max_x * 1.25],
                                        zeroline=True,
                                        zerolinewidth=2,
                                        zerolinecolor="#64748b",
                                    ),
                                    yaxis=dict(title=""),
                                    legend=dict(
                                        orientation="h",
                                        yanchor="bottom",
                                        y=1.02,
                                        xanchor="right",
                                        x=1,
                                    ),
                                )

                                # Clean positive tick labels for both linear and log10 modes
                                if use_div_log:
                                    log_ticks = [-5, -4, -3, -2, -1, 0, 1, 2, 3, 4, 5]
                                    log_labels = ["100k", "10k", "1k", "100", "10", "0", "10", "100", "1k", "10k", "100k"]
                                    fig_vol_div.update_xaxes(tickvals=log_ticks, ticktext=log_labels)
                                else:
                                    tick_step = max(1, round(max_x / 4, -2))
                                    tick_vals = [-tick_step * i for i in range(4, 0, -1)] + [0] + [tick_step * i for i in range(1, 5)]
                                    fig_vol_div.update_xaxes(
                                        tickvals=tick_vals,
                                        ticktext=[f"{abs(int(v)):,}" for v in tick_vals],
                                    )

                                st.plotly_chart(fig_vol_div, use_container_width=True)


                                # with st.expander("View Top 20 Correlated Pairs Data Table"):
                                #     st.dataframe(
                                #         mb_filtered.sort_values(
                                #             by=["lift", "bought_together_orders"], ascending=False
                                #         ).head(20)[
                                #             [
                                #             "high_basket_product",
                                #             "high_basket_dept",
                                #             "low_basket_product",
                                #             "low_basket_dept",
                                #             "bought_together_orders",
                                #             "confidence_high_to_low",
                                #             "lift",
                                #             ]
                                #         ],
                                #         hide_index=True,
                                #         use_container_width=True,
                                #     )
                    except Exception as mb_err:
                        st.info(
                            f"Please build gold_market_basket_hourly in the first Gold tab to view this chart. ({mb_err})"
                        )

                    # --- Shopping Behavior: Cart Position vs. Reorder Rate Quadrant ---
                    # --- Scenario D: Cart Position vs. Reorder Rate Quadrant ---
                    st.subheader("Shopping Behavior: Cart Priority vs. Reorder Loyalty", anchor=False)

                    beh_col1, beh_col2 = st.columns([1, 1])
                    with beh_col1:
                        top_n_products = st.slider("Number of Top Products", 20, 200, 100, step=10, key="cart_beh_top_n")
                    with beh_col2:
                        reverse_x = st.checkbox("Put 1st-Added Items on Right (Reverse X-Axis)", value=True, key="cart_beh_rev_x")

                    # Query directly from fact_order_products (or compute from f_cat if total_cart_position is added)
                    @st.cache_data(ttl=600)
                    def fetch_cart_behavior(proj_id: str, gold_ds: str, credentials_path: str, d_start: int, d_end: int, h_start: int, h_end: int, limit_n: int):
                        _, client = get_gcp_clients(proj_id, credentials_path)
                        query = f"""
                        SELECT
                            product_name,
                            ANY_VALUE(department) AS department,
                            COUNT(*) AS item_volume,
                            ROUND(AVG(add_to_cart_order), 2) AS avg_cart_position,
                            ROUND(AVG(reordered) * 100, 1) AS reorder_rate_pct
                        FROM `{proj_id}.{gold_ds}.fact_order_products`
                        WHERE order_dow BETWEEN @d_start AND @d_end
                        AND order_hour_of_day BETWEEN @h_start AND @h_end
                        AND product_name IS NOT NULL
                        GROUP BY product_name
                        ORDER BY item_volume DESC
                        LIMIT @limit_n
                        """
                        job_config = bigquery.QueryJobConfig(
                            query_parameters=[
                                bigquery.ScalarQueryParameter("d_start", "INT64", int(d_start)),
                                bigquery.ScalarQueryParameter("d_end", "INT64", int(d_end)),
                                bigquery.ScalarQueryParameter("h_start", "INT64", int(h_start)),
                                bigquery.ScalarQueryParameter("h_end", "INT64", int(h_end)),
                                bigquery.ScalarQueryParameter("limit_n", "INT64", int(limit_n)),
                            ]
                        )
                        return client.query(query, job_config=job_config).to_dataframe()

                    df_beh = fetch_cart_behavior(
                        project_id, dataset_gold, cred_path,
                        dow_range[0], dow_range[1], hour_range[0], hour_range[1], top_n_products
                    )

                    if not df_beh.empty:
                        med_pos = float(df_beh["avg_cart_position"].median())
                        med_reord = float(df_beh["reorder_rate_pct"].median())

                        def assign_behavior_quadrant(row):
                            early_cart = row["avg_cart_position"] <= med_pos
                            high_reord = row["reorder_rate_pct"] >= med_reord
                            if early_cart and high_reord:
                                return "Destination Drivers (Early Cart, High Reorder)"
                            elif not early_cart and high_reord:
                                return "Habitual Add-Ons (Late Cart, High Reorder)"
                            elif early_cart and not high_reord:
                                return "Planned Discovery (Early Cart, Low Reorder)"
                            else:
                                return "Checkout Impulse (Late Cart, Low Reorder)"

                        df_beh["Quadrant"] = df_beh.apply(assign_behavior_quadrant, axis=1)

                        fig_beh = px.scatter(
                            df_beh,
                            x="avg_cart_position",
                            y="reorder_rate_pct",
                            color="Quadrant",
                            size="item_volume",
                            size_max=30,
                            hover_name="product_name",
                            hover_data={
                                "department": True,
                                "avg_cart_position": ":.2f",
                                "reorder_rate_pct": ":.1f",
                                "item_volume": ":,",
                                "Quadrant": False,
                            },
                            labels={
                                "avg_cart_position": "Average Add-to-Cart Position (1 = First Item)",
                                "reorder_rate_pct": "Reorder Rate (%)",
                            },
                            color_discrete_map={
                                "Destination Drivers (Early Cart, High Reorder)": "#1f77b4",
                                "Habitual Add-Ons (Late Cart, High Reorder)": "#2ca02c",
                                "Planned Discovery (Early Cart, Low Reorder)": "#ff7f0e",
                                "Checkout Impulse (Late Cart, Low Reorder)": "#d62728",
                            },
                        )

                        fig_beh.add_vline(
                            x=med_pos,
                            line_dash="dash",
                            line_color="gray",
                            annotation_text=f"Median Position: {med_pos:.1f}",
                        )
                        fig_beh.add_hline(
                            y=med_reord,
                            line_dash="dash",
                            line_color="gray",
                            annotation_text=f"Median Reorder: {med_reord:.1f}%",
                        )

                        if reverse_x:
                            fig_beh.update_xaxes(autorange="reversed")

                        fig_beh.update_layout(
                            height=550,
                            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                        )
                        st.plotly_chart(fig_beh, use_container_width=True)

            
            except Exception as e:
                st.info(
                f"Please build gold_kpi_category_hourly and gold_kpi_traffic_hourly in Gold Layer: Import Silver Dataset to Gold Dataset first. ({e})"
                )
