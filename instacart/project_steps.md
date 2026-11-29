## Preparation

Create the conda environment based on the `environment.yml` file. 
We will also be using google cloud acocunt for this project. 

```
conda env update -f environment.yml
conda activate instacart-dbt
pip install -r requirements.txt
```
[environment](/instacart/assets/environment.yml)


Download the csv files from https://www.kaggle.com/datasets/psparks/instacart-market-basket-analysis/data

[Schema](/instacart/assets/instacart_erd.png)


## Orchestration

Transform the csv files to tables in DuckDB by DBT. 

```
dbt init instacart_duckdb
```
Create directory instacart_duckdb

```
[0m18:09:11.797955 [debug] [MainThread]: Sending event: {'category': 'dbt', 'action': 'invocation', 'label': 'start', 'context': [<snowplow_tracker.self_describing_json.SelfDescribingJson object at 0x7c68425c0690>, <snowplow_tracker.self_describing_json.SelfDescribingJson object at 0x7c683faea8d0>, <snowplow_tracker.self_describing_json.SelfDescribingJson object at 0x7c683f953b10>]}


============================== 18:09:11.801159 | c771152f-f075-4cb4-a120-640772e904fd ==============================
[0m18:09:11.801159 [info ] [MainThread]: Running with dbt=1.11.11
[0m18:09:11.801581 [debug] [MainThread]: running dbt with arguments {'indirect_selection': 'eager', 'log_format': 'default', 'version_check': 'True', 'warn_error': 'None', 'write_json': 'True', 'use_colors': 'True', 'target_path': 'None', 'quiet': 'False', 'log_cache_events': 'False', 'use_experimental_parser': 'False', 'introspect': 'True', 'cache_selected_only': 'False', 'profiles_dir': '/home/alpha7/.dbt', 'static_parser': 'True', 'debug': 'False', 'warn_error_options': 'WarnErrorOptionsV2(error=[], warn=[], silence=[])', 'partial_parse': 'True', 'empty': 'None', 'printer_width': '80', 'invocation_command': 'dbt init instacart_duckdb', 'send_anonymous_usage_stats': 'True', 'no_print': 'None', 'log_path': 'logs', 'fail_fast': 'False'}
[0m18:09:11.819833 [debug] [MainThread]: Starter project path: /home/alpha7/miniconda3/envs/elt/lib/python3.11/site-packages/dbt/include/starter_project
[0m18:09:11.825188 [info ] [MainThread]: 
Your new dbt project "instacart_duckdb" was created!

For more information on how to configure the profiles.yml file,
please consult the dbt documentation here:

  https://docs.getdbt.com/docs/configure-your-profile

One more thing:

Need help? Don't hesitate to reach out to us via GitHub issues or on Slack:

  https://community.getdbt.com/

Happy modeling!
```

