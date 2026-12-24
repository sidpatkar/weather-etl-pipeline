output "bucket" {
  description = "Set as WEATHER_BUCKET in .env"
  value       = aws_s3_bucket.weather.bucket
}

output "pipeline_role_arn" {
  description = "Set as role_arn of the weather-pipeline profile in ~/.aws/config"
  value       = aws_iam_role.pipeline.arn
}
