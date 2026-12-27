variable "aws_region" {
  description = "AWS region shared by the ECR repositories and GitHub OIDC provider."
  type        = string
  default     = "us-east-1"
}

variable "github_repository" {
  description = "GitHub repository in owner/name form."
  type        = string

  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repository))
    error_message = "Use the GitHub repository form owner/name."
  }
}
