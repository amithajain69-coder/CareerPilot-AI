output "state_bucket_name" {
  description = "Use this bucket when initializing the shared and environment S3 backends."
  value       = aws_s3_bucket.terraform_state.id
}

output "state_bucket_region" {
  description = "AWS region containing the Terraform state bucket."
  value       = var.aws_region
}
