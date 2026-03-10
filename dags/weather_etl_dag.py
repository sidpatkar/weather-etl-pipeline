import sys
import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.operators.bash import BashOperator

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
    description="Daily weather data pipeline: Open-Meteo API → PostgreSQL → dbt",
    schedule="@daily",
    start_date=datetime(2025, 12, 1),
    catchup=False,
    tags=["weather", "etl"],
) as dag:

    ingest_weather = PythonOperator(
        task_id="ingest_weather",
        python_callable=run_ingestion,
        op_kwargs={"execution_date": "{{ ds }}"},
    )

    dbt_run = BashOperator(
        task_id="dbt_run",
        bash_command=(
            "dbt run "
            "--project-dir /opt/airflow/dbt/weather_dbt "
            "--profiles-dir /opt/airflow/dbt/weather_dbt"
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
