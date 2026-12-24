import os
import sys
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator

sys.path.insert(0, os.environ.get("AIRFLOW_HOME", "/opt/airflow"))
from scripts.ingest_weather import run as run_ingestion

default_args = {
    "owner": "siddhant",
    "depends_on_past": False,
    "email_on_failure": False,
    "email_on_retry": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="weather_etl_pipeline",
    default_args=default_args,
    description="Daily weather data pipeline: Open-Meteo API → PostgreSQL or S3 → dbt",
    schedule="@daily",
    start_date=datetime(2025, 12, 1),
    catchup=False,
    max_active_runs=1,  # two dbt runs must not rebuild the same tables at once
    tags=["weather", "etl"],
) as dag:
    ingest_weather = PythonOperator(
        task_id="ingest_weather",
        python_callable=run_ingestion,
        op_kwargs={"execution_date": "{{ ds }}", "run_id": "{{ run_id }}"},
    )

    dbt_run = BashOperator(
        task_id="dbt_run",
        bash_command=(
            "dbt run "
            "--project-dir /opt/airflow/dbt/weather_dbt "
            "--profiles-dir /opt/airflow/dbt/weather_dbt "
            """--vars '{"start_date": "{{ ds }}", "end_date": "{{ ds }}"}'"""
        ),
    )

    dbt_test = BashOperator(
        task_id="dbt_test",
        bash_command=(
            "dbt test "
            "--project-dir /opt/airflow/dbt/weather_dbt "
            "--profiles-dir /opt/airflow/dbt/weather_dbt"
        ),
    )

    ingest_weather >> dbt_run >> dbt_test
