module "application" {
  source = "../../modules/application"

  name                     = "production"
  aws_region               = var.aws_region
  vpc_cidr                 = "10.30.0.0/16"
  domain_name              = var.domain_name
  hosted_zone_id           = var.hosted_zone_id
  github_repository        = var.github_repository
  github_environment       = "production"
  github_oidc_provider_arn = var.github_oidc_provider_arn
  backend_repository_arn   = var.backend_repository_arn
  frontend_repository_arn  = var.frontend_repository_arn

  instance_type           = "t3.small"
  database_instance_class = "db.t4g.micro"
  database_storage_gb     = 20
  deletion_protection     = true
  tags = {
    CostCenter = "production"
  }
}
