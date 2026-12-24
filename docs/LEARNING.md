# How this project works, and why

A guided tour of the code for someone learning data engineering on AWS. The
[README](../README.md) is the short version.

## The idea in one paragraph

Every day, a Python script asks a weather API for yesterday's hourly weather in five cities.
It checks the answer, stores it, and writes down how the load went. dbt then turns the hourly
rows into daily summaries with SQL and tests the result. Airflow runs those steps in order. The
same code works with two warehouses: PostgreSQL on your own machine, or files in S3 queried by
Athena. One setting, `PIPELINE_TARGET`, picks between them.

## What was built, where, and why

| What | Where | Why it is built this way |
|---|---|---|
| API client and response check | `scripts/open_meteo.py` | Retries temporary errors with growing waits. Fails if a field is missing or its type or unit changed, because wrong data is worse than no data. A new field is only logged, because it breaks nothing. |
| Storage | `scripts/storage.py` | Two classes with the same three methods, one for Postgres and one for S3. The ingestion code never needs to know which one it has. |
| Daily load | `scripts/ingest_weather.py` | Loads each city separately. If one fails, the others still load, and then the run fails so that Airflow retries it. |
| Backfill | `scripts/backfill.py` | Loads a date range, then runs dbt once for that range. |
| Schedule | `dags/weather_etl_dag.py` | Passes the run's date to both ingestion and dbt, so a re-run of an old day touches only that day. |
| SQL models | `dbt/weather_dbt/models/` | Staging cleans, intermediate aggregates to days, marts add meaning. |
| Helper macros | `dbt/weather_dbt/macros/` | `avg_1dp` hides a rounding difference between the warehouses. `load_window` limits an incremental run to the loaded dates. |
| Data tests | `_schema.yml` files, `dbt/weather_dbt/tests/` | Run after every load. |
| AWS resources | `terraform/` | One file per topic: storage, catalog, iam, budget. |
| Checks on every pull request | `.github/workflows/ci.yml` | Lint, types, unit tests, a real dbt build on Postgres, and Terraform validation. |

## Running a day twice

The most important property of the pipeline is that repeating a load is harmless (the word for
this is *idempotent*). Each layer does it differently:

- **PostgreSQL raw table:** a unique key on city and hour. A second load updates the row.
- **S3 files:** the file name is built from the date and city. A second load replaces the file.
- **dbt daily tables:** keyed on city and date. Postgres deletes and re-inserts those days;
  Athena uses a `MERGE`.
- **Run history:** the exception. Every attempt adds a row, because it is a log.

## How each AWS service is used

**S3** stores files. One bucket, with a folder-like prefix per purpose:

| Prefix | Contents | Written by |
|---|---|---|
| `raw/date=…/city=…/` | API responses, byte for byte | Python |
| `hourly/observation_date=…/` | Checked hourly rows as Parquet | Python |
| `pipeline_runs/logical_date=…/` | One small Parquet file per load attempt | Python |
| `dbt/` | Daily tables and marts | dbt, through Athena |
| `athena-results/` | Query output, deleted after 7 days | Athena |

Parquet stores data by column and compresses it, so a query reads only the columns it needs.

**Glue Data Catalog** stores no data. It says "the table `weather_hourly` has these columns, and
its files are at this S3 path". Athena needs it to treat files as tables. The usual way to fill
it is a *crawler*, which scans S3 and costs money. Here Terraform defines the tables, and
*partition projection* tells Athena how to work out the folder for each date by itself.

**Athena** runs SQL directly on the S3 files. There is no server to keep running; you pay for the
data each query reads, with a minimum of 10 MB. The *workgroup* holds the settings, including the
limit that cancels any query reading more than 100 MiB.

**Iceberg** is a table format, not an AWS service. Plain Parquet files cannot be updated in
place. Iceberg adds metadata that tracks which files make up the table, which is what makes
`MERGE` possible. The two daily tables use it.

**IAM** decides who may do what. The pipeline uses a *role*: you ask AWS for temporary
credentials for it, and they expire after 1 to 12 hours, depending on how you sign in. The role can write weather data and manage
dbt's tables. It cannot delete source data, change the raw tables, or touch anything else.

**AWS Budgets** sends an email when costs pass half the monthly budget, or are forecast to
exceed it. It warns; it does not switch anything off.

**Terraform** describes all of this in files. `plan` shows what would change, `apply` makes it
so, and `destroy` removes it. Terraform records what it created in a *state file*, kept locally
here because one person works on it. A team would keep it in S3 with locking.

## Lessons from building it

- **Enforcing the workgroup's settings would have lost data.** dbt would then have written tables
  under `athena-results/`, where files are deleted after 7 days. The setting is off, and the scan
  limit works without it.
- **Partition projection has a hidden cost.** Athena sends S3 one request per possible date, even
  for dates with no data. `first_date` in `terraform/variables.tf` keeps that range short. Dates
  before it are invisible to Athena, so lower it before backfilling further back.
- **The same SQL can round differently.** `avg()` of a decimal keeps its scale in Athena but gets
  extra digits in Postgres. The `avg_1dp` macro makes both agree.
- **dbt and Airflow needed different versions of the same library.** dbt has its own virtual
  environment inside the Docker image.
- **For tiny data, the minimum charge is the price.** A dbt run read 1.2 MB in 35 queries, but was
  billed for about 300 MB, because every query counts as at least 10 MB. Fewer queries would save
  more than smaller files.
- **Mounting `~/.aws` into a container gives it all your AWS credentials.** The container now gets
  only a temporary session for the pipeline role.

## Ten questions and answers

**1. What happens if the pipeline runs twice for the same date?**
The result is the same. Raw rows are updated, S3 files are replaced, and the daily tables are
rebuilt for that date only. The run history gains a second entry.

**2. Why Athena and not Redshift?**
The data is tiny and queried once a day. Athena costs nothing while idle, whereas a Redshift
cluster is paid for around the clock. Redshift makes sense with many users, constant queries, or
a need for consistently fast answers.

**3. Why are some models incremental and one not?**
A new day only changes that day's rows in the daily tables, so rebuilding history would be waste.
The city comparison averages over all days, so every new day changes every row, and a full
rebuild is the simplest correct choice.

**4. Why does the incremental filter use the run's dates and not "newer than the latest row"?**
"Newer than the latest" skips a backfill of old dates. Passing the dates makes a backfill and a
daily run work the same way.

**5. What happens when the API changes?**
A missing or renamed field, or a changed type or unit, fails that city's load with a message
naming the field. The raw response is already saved in S3 for inspection, and nothing wrong
reaches the tables. A new field is logged and ignored.

**6. How do you know whether yesterday worked without opening Airflow?**
Query `mart_pipeline_runs`: status, cities, rows, attempts and duration per date. A day that never
ran has no row at all.

**7. Why partition by date?**
Queries filter by date, so Athena can skip every other folder. The trade-off is many small files.
At a larger volume I would merge them into bigger ones, because opening files has a cost too.

**8. How is access to AWS limited?**
The pipeline has its own role with only the actions it needs, on only its own bucket prefixes and
databases. Credentials are temporary, and only the Airflow scheduler receives them.

**9. How would this change with 1,000 times the data?**
Fetch many locations per API call and in parallel, write fewer and larger files, partition the
daily tables, and run dbt tests only on new dates. Airflow would move off the laptop.

**10. What are its weak points?**
Airflow runs on one machine, so a powered-off laptop means a missed day that needs a backfill.
AWS sessions expire, so AWS mode is not unattended. There are no alerts beyond a failed Airflow
task. CI checks the Athena models only by parsing them, since it has no AWS account.
