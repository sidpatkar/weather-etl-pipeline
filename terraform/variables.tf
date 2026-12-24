variable "region" {
  description = "AWS region for all resources"
  type        = string
  default     = "eu-central-1"
}

variable "alert_email" {
  description = "Address that receives the budget alerts"
  type        = string
}

variable "trusted_principal_arn" {
  description = "ARN of the IAM user or role allowed to assume the pipeline role"
  type        = string
}

variable "monthly_budget_usd" {
  description = "Monthly cost at which the budget alert fires"
  type        = number
  default     = 5
}

variable "max_bytes_per_query" {
  description = "Athena cancels any query that scans more than this"
  type        = number
  default     = 104857600 # 100 MiB, about $0.0005 per query
}

variable "first_date" {
  description = "Oldest date Athena looks for. Lower it before backfilling older dates. Each day in the range costs one S3 LIST request per unfiltered query, so keep it recent."
  type        = string
  default     = "2026-10-01"
}
