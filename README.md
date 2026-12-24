# Weather ETL Pipeline

[![CI](https://github.com/sidpatkar/weather-etl-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/sidpatkar/weather-etl-pipeline/actions/workflows/ci.yml)

A daily batch pipeline that loads hourly weather for five Dutch cities, checks it, and turns it
into tested daily summaries. It runs in two modes from the same code: on **PostgreSQL** with
nothing but Docker, or on **AWS** with S3, Glue and Athena.

What it is built to do well:

- **Repeat safely.** Loading a day again gives the same result, whether by retry or backfill.
- **Fail visibly.** A renamed field, changed unit or missing city stops the run with a clear error.
- **Explain itself.** Every load attempt is recorded in a table you can query.
- **Stay cheap.** No servers in AWS, a scan limit on every query, and a budget alert.

> **Status:** both modes were run and measured on 24 December 2026. The AWS environment was
> deployed for those measurements and is not kept running; Terraform can recreate it.

## Architecture

```mermaid
flowchart LR
    API[Open-Meteo API]

    subgraph Docker["Docker Compose"]
        subgraph DAG["Airflow, daily"]
            I[ingest<br/>fetch, validate, load] --> R[dbt run] --> T[dbt test]
        end
        PG[(PostgreSQL)]
    end

    subgraph AWS["AWS, defined in Terraform"]
        S3[(S3<br/>raw JSON, Parquet, Iceberg)]
        GL[Glue Data Catalog]
        AT[Athena]
        AT --- GL
        AT --- S3
    end

    API --> I
    I -- local mode --> PG
    I -- AWS mode --> S3
    R -- local mode --> PG
    R -- AWS mode --> AT
```

Both modes share the same dbt models:

```
raw.weather_hourly ──▶ stg_weather ──▶ int_daily_weather ──┬▶ mart_daily_summary
                                                           └▶ mart_city_comparison
raw.pipeline_runs  ──────────────────────────────────────────▶ mart_pipeline_runs
```

## Stack

| Tool | Role |
|---|---|
| Python | Ingestion, validation, backfill |
| Apache Airflow | Daily schedule and retries |
| dbt | SQL models and data tests, on Postgres and Athena |
| PostgreSQL | Local warehouse |
| Amazon S3, Glue Data Catalog, Athena | Storage, table definitions and queries on AWS |
| Terraform | All AWS resources |
| GitHub Actions | Checks on every pull request |

## Measured results

From real runs against the live API on 24 December 2026, with Airflow on a laptop:

| Measurement | PostgreSQL | AWS (Athena) |
|---|---|---|
| Backfill, including dbt build and tests | 113 days, 13,560 rows in 2 min 39 s | 84 days, 10,080 rows in 3 min 10 s |
| Failed city loads in that backfill | 0 of 565 | 0 of 420 |
| One daily Airflow run, 120 rows | 10 s | 48 s |
| Loading 7 days a second time | No change in counts or checksums | No change in counts or checksums |
| dbt tests | 24 of 24 passed | 24 of 24 passed |

**Both warehouses agree.** For the 84 days loaded into both, all 420 rows of the daily summary
are identical in Postgres and Athena.

**A full dbt run on Athena costs about $0.0014.** It sends 35 queries that read 1.2 MB in total.
Athena bills at least 10 MB per query, so the minimum sets the price, not the data.

## Run it locally

You need [Docker](https://www.docker.com/products/docker-desktop/) with about 4 GB of memory.
No AWS account or API key.

```bash
git clone https://github.com/sidpatkar/weather-etl-pipeline.git
cd weather-etl-pipeline
docker compose up -d --build
```

Airflow is at http://localhost:8080 (admin / admin). Switch on `weather_etl_pipeline` and it
loads yesterday. To load more history and look at the result:

```bash
docker compose exec airflow-scheduler python -m scripts.backfill 2026-12-01 2026-12-22

docker compose exec postgres psql -U warehouse -d weather_warehouse \
  -c "SELECT * FROM public_marts.mart_city_comparison;" \
  -c "SELECT * FROM public_marts.mart_pipeline_runs ORDER BY logical_date;"
```

`docker compose down` stops everything; adding `-v` also deletes the data. If you ran an earlier
version, use `down -v` once, because the database tables are only created on an empty volume.

## Run it on AWS

You need the [AWS CLI](https://docs.aws.amazon.com/cli/) with a profile that may create
resources, and [Terraform](https://developer.hashicorp.com/terraform/install) 1.10 or newer.

**1. Create the resources.** Fill in your email and IAM ARN, and read the plan before applying.

```bash
cp terraform/terraform.tfvars.example terraform/terraform.tfvars
terraform -chdir=terraform init
terraform -chdir=terraform plan
terraform -chdir=terraform apply
```

**2. Add a profile for the pipeline role** to `~/.aws/config`, using the `pipeline_role_arn` output:

```ini
[profile weather-pipeline]
role_arn = <pipeline_role_arn>
source_profile = default
region = ap-south-1
duration_seconds = 43200
```

If `default` signs in with a Builder ID, IAM Identity Center or another role, AWS limits the
session to one hour, so use `duration_seconds = 3600`.

**3. Put the `bucket` output in a `.env` file:** `WEATHER_BUCKET=weather-etl-<account id>`

**4. Start a session and run.** The container only receives this temporary session, never your
own credentials. Repeat the first command when the session expires.

```bash
aws configure export-credentials --profile weather-pipeline --format process > aws/session.json
docker compose -f docker-compose.yml -f docker-compose.aws.yml up -d --build
docker compose exec airflow-scheduler python -m scripts.backfill 2026-12-01 2026-12-22
```

In Windows PowerShell 5, replace `> aws/session.json` with
`| Out-File -Encoding ascii aws/session.json`.

### Tear it down

```bash
terraform -chdir=terraform destroy
```

This deletes everything the project created in AWS, **including all data in the bucket**. The
weather data can be loaded again; the run history cannot.

## Cost

For one run a day in Mumbai, at December 2026 list prices. The Athena row uses the measured cost
per run. The other rows are estimates.

| Item | Basis | Per month |
|---|---|---|
| Athena | Measured $0.0014 per run, $5 per TB | $0.04 |
| S3 requests | One LIST per date in range for each unfiltered query, $0.005 per 1,000 | $0.15, rising to about $0.80 after a year |
| S3 storage | About 47 KB a day of source files, $0.025 per GB | Under $0.01 |
| Glue Data Catalog | Inside the free tier of 1 million objects and requests | $0 |
| **Total** | | **About $0.20, rising to about $0.90** |

Three limits protect the budget: Athena cancels any query that scans over 100 MiB, query results
are deleted after 7 days, and AWS Budgets sends an email at half of $5 spent. The budget only
warns; it does not stop spending.

## Design decisions

| Decision | Why | Trade-off |
|---|---|---|
| Airflow stays local | Managed Airflow on AWS would cost far more than everything else together | The machine must be on; missed days need a backfill |
| Athena, not Redshift | Nothing to pay while idle, and the data is small | Each query takes seconds, so it does not suit an interactive app |
| Reloads overwrite existing rows | The API can revise recent values, and the latest answer should win | Postgres keeps no older versions; S3 keeps them for 30 days |
| dbt rebuilds the dates it is given | "Newer than the last row" would skip backfills of older dates | The caller must pass the dates; a test catches it if they are wrong |
| Iceberg for the daily tables on Athena | `MERGE` updates rows in place, matching the behaviour on Postgres | Each run adds small files that would need compaction at scale |
| Partition projection, no crawler | Free, and new dates are visible at once | Dates before `first_date` are invisible until it is changed |
| Missing fields fail, new fields are logged | A missing field makes the data wrong; a new one does not | An unexpected field needs someone to read the log |
| Role with temporary credentials | No access key that could leak | AWS mode needs a new session at least every 12 hours |

## What the tests check

**Python unit tests** cover response validation (renamed field, changed type or unit, short day,
new field), S3 file layout and overwriting, one failing city, and backfill date ranges.

**dbt data tests** run after every load, on both warehouses:

| Check | Catches |
|---|---|
| Key columns are never empty (13 tests) | Broken loads and joins |
| City names and run statuses are known values | A typo or an undeclared city |
| Unique hourly id, unique city + date, one row per city and per run date | Duplicates from a reload |
| Temperatures between -40 and 50 °C | Nonsense values |
| At least 12 hourly readings per city and day | Averages based on too little data |
| Rows loaded equal rows received | Rows lost while writing |
| Every loaded day appears in the daily mart | An incremental run with the wrong dates |

**CI** runs lint, type checks and unit tests, builds the dbt project on a real Postgres including
an incremental run, parses it for Athena, and validates the Terraform.

## Known limits

- CI only parses the Athena models, because it has no AWS account.
- Terraform state is stored locally, which suits one person. A team would need a shared backend.
- The run history covers ingestion. dbt's own timings are in the Airflow logs.

## More

[docs/LEARNING.md](docs/LEARNING.md) explains each part, how each AWS service is used, and
answers ten common questions about the design.

Weather data by [Open-Meteo](https://open-meteo.com/). Code under the [MIT License](LICENSE).
