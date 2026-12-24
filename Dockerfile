FROM apache/airflow:2.10.4-python3.11

USER airflow

COPY requirements.txt requirements-dbt.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements.txt
RUN python -m venv /home/airflow/dbt-venv \
    && /home/airflow/dbt-venv/bin/pip install --no-cache-dir -r /tmp/requirements-dbt.txt \
    && ln -s /home/airflow/dbt-venv/bin/dbt /home/airflow/.local/bin/dbt
