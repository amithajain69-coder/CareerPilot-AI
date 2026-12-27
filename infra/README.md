# AWS infrastructure and deployment

## Architecture and resource inventory

Each environment is an independent Terraform root calling the reusable
`modules/application` module. Dev uses `dev.example.com`-style DNS and the
`dev` GitHub Environment; production has a separate VPC, database, host,
load-balancer, secret and approval-gated GitHub Environment.

- **VPC, subnets, internet gateway and route table:** two public subnets host
  the load balancer and single application host; two isolated private subnets
  hold RDS. There is no NAT Gateway, reducing fixed monthly cost. The host has
  an outbound public route but accepts app traffic only from the ALB security
  group. SSH is not opened.
- **Application Load Balancer, ACM and Route 53:** HTTPS terminates at ACM;
  HTTP redirects to HTTPS. `/` and `/api` are forwarded unchanged to the same
  frontend origin, whose Nginx config proxies `/api` to FastAPI. This
  same-origin setup supports secure authentication cookies without permissive
  CORS.
- **EC2, instance profile and SSM:** one small Amazon Linux host runs the
  backend and frontend Docker images. Instance Metadata Service v2 is required.
  Systems Manager is used for deployments instead of SSH. The host role can
  pull from only the two ECR repositories and read only that environment's
  application and RDS secrets.
- **RDS PostgreSQL:** encrypted gp3 storage, private subnets, no public access,
  security-group access only from the app host, and seven days of automated
  backups. Production enables deletion protection. This is a single-AZ,
  non-HA database and is not suitable for workloads that require a production
  availability SLA without scaling the architecture.
- **Secrets Manager:** RDS manages its master password. A separate, initially
  empty application secret stores the JWT signing key and optional OpenAI
  settings. A third secret is populated during the first deployment with
  randomly generated credentials for a database role limited to schema
  operations; the API does not use the RDS master account. Terraform does not
  accept plaintext application secrets as inputs.
- **ECR:** immutable commit-and-attempt image tags, scan-on-push, and lifecycle
  retention of the ten most recent tagged images.
- **IAM/OIDC:** GitHub Actions assumes narrowly scoped roles using OIDC.
  Publishing is restricted to `main`; deploy roles trust only their matching
  GitHub Environment. No long-lived AWS access keys are needed in GitHub.
- **Terraform state:** `bootstrap` creates a private, TLS-only, encrypted,
  versioned S3 bucket. The `shared`, `dev`, and `production` roots use separate
  state keys and native S3 lockfiles.

The app host's Docker volume preserves uploaded resumes across container
replacements, but not if the EC2 instance is replaced or its root volume is
lost. Back up and restore uploads before replacing the host; for durable
multi-instance operation, move uploads to S3 and update the storage service.

## Cost estimate (us-east-1)

Indicative monthly on-demand estimates, USD, per continuously running
environment:

| Resource | Approximate monthly cost |
| --- | ---: |
| Small EC2 host + 30 GB gp3 root disk | $18–$25 |
| Public ALB base charge | $16–$20 |
| Single-AZ `db.t4g.micro` + 20 GB gp3 RDS | $15–$25 |
| Secrets Manager, Route 53 hosted-zone share, ECR storage/logs | $2–$8 |
| **Estimated total per environment** | **$51–$78** |
| **Dev and production combined** | **$102–$156** |

These are planning estimates, not a quote; check current AWS Pricing Calculator
rates in the target region before approval. They exclude taxes, domain
registration, significant traffic/ALB capacity units, data transfer, backups
above included allowances, OpenAI usage, and support. Free-tier eligibility
can reduce early costs. The no-NAT, single-host, single-AZ design saves money
but does not provide high availability.

## One-time setup

Prerequisites: Terraform 1.10+, AWS CLI authenticated as an administrator
authorized to provision the resources below, a Route 53 public hosted zone,
and a GitHub repository with Actions enabled. Commands below use PowerShell
from the repository root. Replace every example value; do not commit state,
secrets, or real `*.tfvars` files.

1. **Review costs and plans first.** Read this estimate, choose DNS hostnames,
   and inspect each `terraform plan`. Applying provisions billable AWS
   resources. This repository does not apply or deploy infrastructure for you.
2. **Create the state bucket.** Use a globally unique bucket name:

   ```powershell
   terraform -chdir=infra/bootstrap init
   terraform -chdir=infra/bootstrap plan -var="state_bucket_name=cp-tfstate-unique-name"
   terraform -chdir=infra/bootstrap apply -var="state_bucket_name=cp-tfstate-unique-name"
   ```

   The bootstrap state is local. Store it in a secure location and back it up;
   it contains resource identifiers and is needed to manage the bucket.
3. **Provision shared resources.** The shared root creates ECR repositories,
   the GitHub OIDC provider, and the image-publishing role:

   ```powershell
   terraform -chdir=infra/shared init `
     -backend-config="bucket=cp-tfstate-unique-name" `
     -backend-config="region=us-east-1"
   terraform -chdir=infra/shared plan `
     -var="github_repository=OWNER/REPOSITORY"
   terraform -chdir=infra/shared apply `
     -var="github_repository=OWNER/REPOSITORY"
   ```

   Save the outputs `github_oidc_provider_arn`, `github_build_role_arn`,
   `backend_repository_arn`, and `frontend_repository_arn`.
4. **Provision development and production separately.** For each environment,
   initialize its distinct S3 state key, then plan/apply with the shared
   outputs, public hosted-zone ID, and environment hostname. Example for dev:

   ```powershell
   terraform -chdir=infra/environments/dev init `
     -backend-config="bucket=cp-tfstate-unique-name" `
     -backend-config="region=us-east-1"
   terraform -chdir=infra/environments/dev plan `
     -var="domain_name=dev.example.com" `
     -var="hosted_zone_id=Z0123456789EXAMPLE" `
     -var="github_repository=OWNER/REPOSITORY" `
     -var="github_oidc_provider_arn=arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com" `
     -var="backend_repository_arn=arn:aws:ecr:us-east-1:123456789012:repository/careerpilot/backend" `
     -var="frontend_repository_arn=arn:aws:ecr:us-east-1:123456789012:repository/careerpilot/frontend"
   ```

   Review the plan and estimated charges before running the corresponding
   `apply` with the same variables. Repeat from
   `infra/environments/production` with `app.example.com` (or your chosen
   hostname). Production deletion protection is enabled. Store these inputs
   in an ignored local `.tfvars` file if desired; do not put secret values in
   variable files.
5. **Set the application secret value.** For each environment, use the AWS
   Secrets Manager console to add a JSON secret value to the Terraform output
   `application_secret_arn`:

   ```json
   {
     "jwt_secret_key": "a-random-secret-at-least-32-characters-long",
     "openai_api_key": "",
     "openai_model": ""
   }
   ```

   Generate a unique JWT key for each environment. If LLM functions are needed,
   add the key and model name obtained for the account. Do not place secrets in
   GitHub variables or Terraform state. The host obtains these values through
   its instance role only when deployment runs.
6. **Configure GitHub repository variables:**

   | Scope | Variable | Value |
   | --- | --- | --- |
   | Repository | `AWS_REGION` | `us-east-1` (or the chosen region) |
   | Repository | `AWS_BUILD_ROLE_ARN` | `github_build_role_arn` shared output |
   | Repository | `ECR_BACKEND_URI` | `backend_repository_url` shared output |
   | Repository | `ECR_FRONTEND_URI` | `frontend_repository_url` shared output |
   | `dev` environment | `AWS_DEPLOY_ROLE_ARN` | Dev `github_deploy_role_arn` |
   | `dev` environment | `AWS_INSTANCE_ID` | Dev `instance_id` |
   | `dev` environment | `SMOKE_TEST_URL` | Dev `application_url` |
   | `production` environment | `AWS_DEPLOY_ROLE_ARN` | Production deploy-role output |
   | `production` environment | `AWS_INSTANCE_ID` | Production `instance_id` |
   | `production` environment | `SMOKE_TEST_URL` | Production `application_url` |

   The role trust policies expect GitHub Environment names exactly `dev` and
   `production`. In repository **Settings → Environments → production**, add
   required reviewers and prevent self-review as appropriate. Optionally add
   required reviewers to `dev`. In **Settings → Branches**, protect `main`,
   require pull requests and the three CI checks, and restrict direct pushes.
7. **Deploy.** Merge a reviewed change into `main`. GitHub Actions revalidates
   the repository, pushes immutable commit-and-attempt-tagged ECR images,
   deploys dev, runs smoke tests, then waits for production approval.
   Approving the production environment
   allows SSM to run migrations and start the same immutable images there.
   Terraform changes still require a separately reviewed manual plan/apply;
   CI only formats, initializes without a backend, and validates Terraform.

## CI checks and troubleshooting

- CI requires Python 3.12, PostgreSQL 16, Node 22, Playwright Chromium, and
  Terraform 1.10.5. Backend tests receive an isolated PostgreSQL test URL;
  coverage must stay at or above 80% for `app.services`.
- If an OIDC assume-role step reports `Not authorized`, check repository name,
  branch, GitHub Environment spelling, the shared OIDC provider, and each
  environment's role ARN. Do not switch to static AWS keys as a workaround.
- If certificate validation or DNS fails, confirm the hostname is in the
  supplied public Route 53 zone and allow ACM DNS validation time to complete.
- If the target is unhealthy, inspect the EC2 instance's SSM managed-node
  status, Docker containers/logs, ALB target health, security groups, and
  `/health` response. Use Session Manager rather than opening SSH.
- If deployment fails during migration, inspect the SSM command output and
  database connectivity. The current container replacement occurs only after
  migrations pass.
- If Terraform state locking or access fails, verify S3 permissions for
  `GetObject`, `PutObject`, `DeleteObject` on the lock/state keys and bucket
  versioning. Never delete a lock file while an apply is active.
- Destroy only after backing up application uploads and database data.
  Disable production RDS deletion protection deliberately, take snapshots,
  review destroy plans, and empty ECR/state resources only when they are no
  longer needed. The Terraform state bucket is intentionally not force-destroyed.

For exact current prices, use the AWS Pricing Calculator with the selected
region, expected uptime, traffic, storage, backup retention, and data transfer.
