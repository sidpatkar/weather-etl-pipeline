resource "aws_s3_bucket" "weather" {
  bucket = "weather-etl-${data.aws_caller_identity.current.account_id}"

  # Lets teardown remove the bucket with its data, which can be backfilled from the API.
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "weather" {
  bucket = aws_s3_bucket.weather.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Reloading a day overwrites its files; versioning keeps the previous answer for a while.
resource "aws_s3_bucket_versioning" "weather" {
  bucket = aws_s3_bucket.weather.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "weather" {
  bucket     = aws_s3_bucket.weather.id
  depends_on = [aws_s3_bucket_versioning.weather]

  rule {
    id     = "expire-old-versions"
    status = "Enabled"
    filter {}

    noncurrent_version_expiration {
      noncurrent_days = 30
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }

  rule {
    id     = "expire-query-results"
    status = "Enabled"

    filter {
      prefix = "athena-results/"
    }

    expiration {
      days = 7
    }
  }
}
