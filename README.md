# Weather Data ETL Pipeline

An automated data pipeline that ingests hourly weather data for 5 Dutch cities, transforms it through a structured dbt model layer, and orchestrates everything with Apache Airflow. The entire stack is containerized with Docker Compose.

## Architecture

```
┌──────────────┐      ┌──────────────────────────────────────────────┐
│  Open-Meteo  │      │            Docker Compose                    │
│  Weather API │      │                                              │
│  (free, no   │ HTTP │  ┌──────────────────────────────────────┐    │
│   API key)   │─────▶│  │         Apache Airflow               │    │
└──────────────┘      │  │                                      │    │
                      │  │  [Ingest] ──▶ [dbt Run] ──▶ [dbt Test] │  │
                      │  └──────┬───────────┬───────────────────┘    │
                      │         │           │                        │
                      │         ▼           ▼                        │
                      │  ┌──────────────────────────────────────┐    │
                      │  │          PostgreSQL                  │    │
                      │  │                                      │    │
                      │  │  raw.weather_hourly                  │    │
                      │  │    └─▶ staging.stg_weather           │    │
                      │  │          └─▶ intermediate.int_daily  │    │
                      │  │                ├─▶ marts.daily_summary│   │
                      │  │                └─▶ marts.city_compare │   │
                      │  └──────────────────────────────────────┘    │
                      └──────────────────────────────────────────────┘
```

## Tech Stack

| Tool | Role |
|------|------|
| Python | API ingestion scripts |
| PostgreSQL | Data warehouse (raw + transformed layers) |
| dbt | SQL transformations (staging → intermediate → marts) |
| Apache Airflow | Orchestration and scheduling |
| Docker Compose | Containerization |

## Data Flow

1. **Extract & Load** — Python script pulls hourly weather data from the Open-Meteo API for Amsterdam, Rotterdam, The Hague, Utrecht, and Eindhoven, then bulk-inserts it into `raw.weather_hourly`. Idempotent via `ON CONFLICT DO NOTHING`.

2. **Transform** (dbt) —
   - **Staging**: Cleans column names, casts types, filters null temperatures
   - **Intermediate**: Aggregates hourly → daily per city (min/max/avg temp, total precipitation, wind stats)
   - **Marts**: Enriches with wind descriptions (Beaufort scale), rainy-day flags, data quality indicators, and a cross-city comparison rollup

3. **Test** — dbt runs data quality checks: not-null constraints, uniqueness, accepted city values, temperature range validation, and minimum observation counts per day.

## Quick Start

**Prerequisites:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) (4GB+ RAM) and [Git](https://git-scm.com/)

```bash
git clone https://github.com/sidpatkar/weather-etl-pipeline.git
cd weather-etl-pipeline

docker compose build
docker compose up -d
# Wait ~60s for initialization, then open http://localhost:8080 (admin/admin)
```

### Run Manually

```bash
# Ingest yesterday's data
docker compose exec airflow-scheduler python /opt/airflow/scripts/ingest_weather.py

# Transform
docker compose exec airflow-scheduler dbt run \
  --project-dir /opt/airflow/dbt/weather_dbt \
  --profiles-dir /opt/airflow/dbt/weather_dbt

# Test
docker compose exec airflow-scheduler dbt test \
  --project-dir /opt/airflow/dbt/weather_dbt \
  --profiles-dir /opt/airflow/dbt/weather_dbt

# Query results
docker compose exec postgres psql -U warehouse -d weather_warehouse \
  -c "SELECT * FROM public_marts.mart_city_comparison;"
```

### Shut Down

```bash
docker compose down        # Stop (data preserved)
docker compose down -v     # Stop and delete all data
```

## dbt Model

```
source: raw.weather_hourly
  └── stg_weather
        └── int_daily_weather
              ├── mart_daily_summary
              └── mart_city_comparison
```

## API

Uses the [Open-Meteo API](https://open-meteo.com/) — free, no API key required. Collects hourly temperature, humidity, precipitation, wind speed, wind direction, and WMO weather codes.

## Documentation & References

Built following official documentation:

- [Apache Airflow](https://airflow.apache.org/docs/apache-airflow/2.10.4/) — DAG authoring, operators, scheduling
- [dbt](https://docs.getdbt.com/docs/introduction) — Models, sources, testing, materializations
- [PostgreSQL](https://www.postgresql.org/docs/16/) — Schema design, constraints, indexing
- [Docker Compose](https://docs.docker.com/compose/) — Multi-container orchestration
- [Open-Meteo API](https://open-meteo.com/en/docs) — Weather data endpoints and parameters

## License

MIT
