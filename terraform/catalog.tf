# Tables the Python code writes to. Partition projection computes the partitions from the
# date range at query time, so no crawler or "add partition" step is needed.
resource "aws_glue_catalog_database" "raw" {
  name = "weather_raw"
}

# dbt creates its own tables here. The databases are defined in Terraform so that the
# pipeline role does not need permission to create databases.
resource "aws_glue_catalog_database" "dbt" {
  for_each = toset(["weather_staging", "weather_intermediate", "weather_marts"])
  name     = each.key
}

locals {
  raw_tables = {
    weather_hourly = {
      prefix    = "hourly"
      partition = "observation_date"
      columns = {
        city             = "string"
        latitude         = "double"
        longitude        = "double"
        timestamp_utc    = "timestamp"
        temperature_c    = "double"
        humidity_pct     = "int"
        precipitation_mm = "double"
        wind_speed_kmh   = "double"
        wind_direction   = "int"
        weather_code     = "int"
        ingested_at      = "timestamp"
      }
    }
    pipeline_runs = {
      prefix    = "pipeline_runs"
      partition = "logical_date"
      columns = {
        run_id           = "string"
        city             = "string"
        status           = "string"
        rows_extracted   = "int"
        rows_loaded      = "int"
        started_at       = "timestamp"
        duration_seconds = "double"
        error            = "string"
      }
    }
  }
}

resource "aws_glue_catalog_table" "raw" {
  for_each = local.raw_tables

  name          = each.key
  database_name = aws_glue_catalog_database.raw.name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    classification                                     = "parquet"
    "projection.enabled"                               = "true"
    "projection.${each.value.partition}.type"          = "date"
    "projection.${each.value.partition}.format"        = "yyyy-MM-dd"
    "projection.${each.value.partition}.range"         = "${var.first_date},NOW"
    "projection.${each.value.partition}.interval"      = "1"
    "projection.${each.value.partition}.interval.unit" = "DAYS"
    "storage.location.template"                        = "s3://${aws_s3_bucket.weather.bucket}/${each.value.prefix}/${each.value.partition}=$${${each.value.partition}}/"
  }

  partition_keys {
    name = each.value.partition
    type = "date"
  }

  storage_descriptor {
    location      = "s3://${aws_s3_bucket.weather.bucket}/${each.value.prefix}/"
    input_format  = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat"

    ser_de_info {
      serialization_library = "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe"
    }

    # Terraform sorts these by name. Athena matches Parquet columns by name, not position.
    dynamic "columns" {
      for_each = each.value.columns
      content {
        name = columns.key
        type = columns.value
      }
    }
  }
}

resource "aws_athena_workgroup" "weather" {
  name          = "weather"
  force_destroy = true

  configuration {
    bytes_scanned_cutoff_per_query = var.max_bytes_per_query

    # Not enforced on purpose: enforcing the output location would make dbt write its
    # tables under athena-results/, where the 7-day expiry would delete them. The
    # bytes-scanned limit applies to every query either way.
    enforce_workgroup_configuration = false

    result_configuration {
      output_location = "s3://${aws_s3_bucket.weather.bucket}/athena-results/"
    }
  }
}
