variable "name" {
  description = "Short environment identifier used in resource names."
  type        = string
}

variable "aws_region" {
  description = "AWS region for all application resources."
  type        = string
}

variable "vpc_cidr" {
  description = "CIDR range for the environment VPC."
  type        = string
}

variable "domain_name" {
  description = "Public DNS name served by the application load balancer."
  type        = string
}

variable "hosted_zone_id" {
  description = "Route 53 public hosted zone containing domain_name."
  type        = string
}

variable "github_repository" {
  description = "GitHub repository in owner/name form."
  type        = string
}

variable "github_oidc_provider_arn" {
  description = "ARN of the shared GitHub Actions OIDC provider."
  type        = string
}

variable "backend_repository_arn" {
  description = "ECR backend repository ARN."
  type        = string
}

variable "frontend_repository_arn" {
  description = "ECR frontend repository ARN."
  type        = string
}

variable "instance_type" {
  description = "EC2 instance type for the single application host."
  type        = string
  default     = "t3.small"
}

variable "database_instance_class" {
  description = "RDS instance class."
  type        = string
  default     = "db.t4g.micro"
}

variable "database_name" {
  description = "Initial PostgreSQL database name."
  type        = string
  default     = "careerpilot"

  validation {
    condition     = can(regex("^[a-z][a-z0-9_]{0,62}$", var.database_name))
    error_message = "Use a lowercase PostgreSQL database identifier."
  }
}

variable "database_username" {
  description = "RDS application database master username."
  type        = string
  default     = "careerpilot_admin"

  validation {
    condition     = can(regex("^[a-z][a-z0-9_]{0,62}$", var.database_username))
    error_message = "Use a lowercase PostgreSQL username."
  }
}

variable "database_storage_gb" {
  description = "Allocated encrypted gp3 database storage."
  type        = number
  default     = 20
}

variable "deletion_protection" {
  description = "Protect the database from accidental deletion."
  type        = bool
  default     = true
}

variable "github_environment" {
  description = "GitHub Actions environment whose reviewers authorize deployments."
  type        = string
}

variable "tags" {
  description = "Additional tags applied to the environment resources."
  type        = map(string)
  default     = {}
}
