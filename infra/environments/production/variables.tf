variable "aws_region" {
  description = "AWS region for the production environment."
  type        = string
  default     = "us-east-1"
}

variable "domain_name" {
  description = "Production application hostname, for example app.example.com."
  type        = string
}

variable "hosted_zone_id" {
  description = "Route 53 public hosted zone ID for domain_name."
  type        = string
}

variable "github_repository" {
  description = "GitHub repository in owner/name form."
  type        = string
}

variable "github_oidc_provider_arn" {
  description = "Output from infra/shared."
  type        = string
}

variable "backend_repository_arn" {
  description = "Output from infra/shared."
  type        = string
}

variable "frontend_repository_arn" {
  description = "Output from infra/shared."
  type        = string
}
