# The pipeline assumes this role through an AWS CLI profile and gets short-lived
# credentials, so there is no pipeline access key to store or leak.
resource "aws_iam_role" "pipeline" {
  name                 = "weather-etl-pipeline"
  assume_role_policy   = data.aws_iam_policy_document.trust.json
  max_session_duration = 43200 # 12 hours, so one session covers a day of work
}

data "aws_iam_policy_document" "trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "AWS"
      identifiers = [var.trusted_principal_arn]
    }
  }
}

resource "aws_iam_role_policy" "pipeline" {
  name   = "weather-etl-pipeline"
  role   = aws_iam_role.pipeline.id
  policy = data.aws_iam_policy_document.pipeline.json
}

locals {
  account_id = data.aws_caller_identity.current.account_id
  glue_arn   = "arn:aws:glue:${var.region}:${local.account_id}"
}

data "aws_iam_policy_document" "pipeline" {
  statement {
    sid       = "FindBucket"
    actions   = ["s3:ListBucket", "s3:GetBucketLocation"]
    resources = [aws_s3_bucket.weather.arn]
  }

  # Source data can be added and replaced, never deleted.
  statement {
    sid     = "WriteSourceData"
    actions = ["s3:GetObject", "s3:PutObject"]
    resources = [
      "${aws_s3_bucket.weather.arn}/raw/*",
      "${aws_s3_bucket.weather.arn}/hourly/*",
      "${aws_s3_bucket.weather.arn}/pipeline_runs/*",
    ]
  }

  # dbt replaces its own tables, which includes deleting the old files.
  statement {
    sid     = "ManageDbtData"
    actions = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:AbortMultipartUpload"]
    resources = [
      "${aws_s3_bucket.weather.arn}/dbt/*",
      "${aws_s3_bucket.weather.arn}/athena-results/*",
    ]
  }

  statement {
    sid = "RunQueries"
    actions = [
      "athena:StartQueryExecution",
      "athena:StopQueryExecution",
      "athena:GetQueryExecution",
      "athena:GetQueryResults",
      "athena:GetWorkGroup",
    ]
    resources = [aws_athena_workgroup.weather.arn]
  }

  statement {
    sid       = "ReadDataCatalog"
    actions   = ["athena:GetDataCatalog", "athena:ListTableMetadata"]
    resources = ["arn:aws:athena:${var.region}:${local.account_id}:datacatalog/AwsDataCatalog"]
  }

  # dbt lists every database in the catalog before it starts, hence database/*.
  statement {
    sid = "ReadCatalog"
    actions = [
      "glue:GetDatabase",
      "glue:GetDatabases",
      "glue:GetTable",
      "glue:GetTables",
      "glue:GetTableVersions",
      "glue:GetPartition",
      "glue:GetPartitions",
    ]
    resources = [
      "${local.glue_arn}:catalog",
      "${local.glue_arn}:database/*",
      "${local.glue_arn}:table/weather_*/*",
    ]
  }

  # The raw database is left out: its tables belong to Terraform.
  statement {
    sid = "ManageDbtTables"
    actions = [
      "glue:CreateTable",
      "glue:UpdateTable",
      "glue:DeleteTable",
      "glue:DeleteTableVersion",
    ]
    resources = concat(
      ["${local.glue_arn}:catalog"],
      [for db in aws_glue_catalog_database.dbt : "${local.glue_arn}:database/${db.name}"],
      [for db in aws_glue_catalog_database.dbt : "${local.glue_arn}:table/${db.name}/*"],
    )
  }
}
