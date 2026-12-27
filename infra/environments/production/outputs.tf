output "application_url" {
  description = "Production application URL."
  value       = module.application.application_url
}

output "instance_id" {
  description = "Set as AWS_INSTANCE_ID in the GitHub production environment."
  value       = module.application.instance_id
}

output "github_deploy_role_arn" {
  description = "Set as AWS_DEPLOY_ROLE_ARN in the GitHub production environment."
  value       = module.application.github_deploy_role_arn
}

output "database_secret_arn" {
  description = "RDS-managed database credential secret."
  value       = module.application.database_secret_arn
}

output "application_secret_arn" {
  description = "Populate this secret with the app configuration JSON."
  value       = module.application.application_secret_arn
}
