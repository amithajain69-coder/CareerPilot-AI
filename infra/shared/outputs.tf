output "github_oidc_provider_arn" {
  description = "Pass this provider ARN to the dev and production environment modules."
  value       = aws_iam_openid_connect_provider.github.arn
}

output "github_build_role_arn" {
  description = "Set this as the repository variable AWS_BUILD_ROLE_ARN."
  value       = aws_iam_role.github_build.arn
}

output "backend_repository_url" {
  description = "Set this as ECR_BACKEND_URI in GitHub Actions."
  value       = aws_ecr_repository.application["backend"].repository_url
}

output "frontend_repository_url" {
  description = "Set this as ECR_FRONTEND_URI in GitHub Actions."
  value       = aws_ecr_repository.application["frontend"].repository_url
}

output "backend_repository_arn" {
  description = "Pass this to each environment module for instance image pull access."
  value       = aws_ecr_repository.application["backend"].arn
}

output "frontend_repository_arn" {
  description = "Pass this to each environment module for instance image pull access."
  value       = aws_ecr_repository.application["frontend"].arn
}

output "aws_account_id" {
  description = "AWS account containing ECR and the GitHub build role."
  value       = data.aws_caller_identity.current.account_id
}
