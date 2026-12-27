output "application_url" {
  description = "HTTPS URL served through the shared frontend/API origin."
  value       = "https://${var.domain_name}"
}

output "instance_id" {
  description = "Set as AWS_INSTANCE_ID in the GitHub environment."
  value       = aws_instance.application.id
}

output "github_deploy_role_arn" {
  description = "Set as AWS_DEPLOY_ROLE_ARN in the GitHub environment."
  value       = aws_iam_role.github_deploy.arn
}

output "database_secret_arn" {
  description = "RDS-managed master credential secret ARN."
  value       = aws_db_instance.application.master_user_secret[0].secret_arn
}

output "application_secret_arn" {
  description = "Create the JSON secret value here after provisioning."
  value       = aws_secretsmanager_secret.application.arn
}

output "database_application_secret_arn" {
  description = "Least-privilege database credentials, created on first deployment."
  value       = aws_secretsmanager_secret.database_application.arn
}

output "load_balancer_dns_name" {
  description = "DNS name of the public application load balancer."
  value       = aws_lb.application.dns_name
}
