# CareerPilot AI

CareerPilot AI helps people turn a resume and a target job description into
clearer, evidence-based application material. It is designed to keep source
facts visible: analysis and generated changes should be grounded in the
provided resume, and proposed edits can be reviewed before export.

## Problem

Job applications often require people to repeatedly connect resume evidence
with different role requirements. Generic resume advice can lose that context
or encourage unsupported claims. CareerPilot provides API workflows for
structured resume review and role-specific drafts while keeping evidence and
review decisions visible.

## Features

### In the web application

- Create an account, sign in, and use a private workspace.
- Upload, preview, list, and delete PDF or DOCX resumes.
- Visit a public, read-only demo containing a fictional resume at
  [`/demo`](#demo-mode).

The Analysis and Job matching workspace routes are currently placeholders;
the corresponding functionality is available through the backend API, not
through interactive result screens in the frontend yet.

### In the backend API

- Email/password registration, login, refresh-token rotation, logout, CSRF
  protection, and account-owned resources.
- Resume extraction and structured parsing for PDF and DOCX uploads (up to
  5 MiB; scanned/image-only PDFs are rejected because OCR is not implemented).
- Resume analysis by category, including score weights and supporting
  evidence.
- ATS compatibility checks with heuristic warnings and suggested fixes.
- Job-description storage and resume matching with quoted resume evidence,
  weighted requirements, and learning suggestions for gaps.
- Company-focused suggestions that cite supplied context and avoid claiming
  access to internal hiring rules.
- Tailored-resume drafts with before/after changes, evidence and fact-check
  status; changes require review, and unsupported changes cannot be accepted.
- DOCX and PDF export after all generated changes have been reviewed.

AI-backed operations require an `OPENAI_API_KEY` and `OPENAI_MODEL`. The model
name is supplied through configuration rather than fixed in application code.

## Architecture

```mermaid
flowchart LR
    Browser[Browser / React app]
    Edge[Same-origin router<br/>Nginx locally or ALB + Nginx in AWS]
    API[FastAPI<br/>routers → services → repositories]
    DB[(PostgreSQL)]
    Files[(Resume file storage)]
    LLM[Configured OpenAI model]
    Actions[GitHub Actions]
    Registry[(Amazon ECR)]
    Host[EC2 app host<br/>SSM deployments]

    Browser -->|/| Edge
    Browser -->|/api/v1| Edge
    Edge -->|static frontend| Browser
    Edge -->|/api/*| API
    API --> DB
    API --> Files
    API -->|AI-backed operations| LLM
    Actions -->|build and publish| Registry
    Actions -->|OIDC + SSM| Host
    Registry -->|pull images| Host
    Host --> API
```

For local development, Docker Compose runs PostgreSQL, the API, and Nginx;
Nginx serves the frontend and proxies `/api` to FastAPI. In AWS, the
environment-specific Terraform roots add an ALB, ACM certificate, Route 53,
EC2, private RDS, Secrets Manager, ECR, and GitHub OIDC roles. See the
[infrastructure guide](infra/README.md) for the deployment design, setup,
required GitHub variables, and cost estimates.

## Screenshots

Replace these placeholders with screenshots captured from a running app. Do
not use real resumes or personal information.

| View | Screenshot |
| --- | --- |
| Landing page | _Screenshot placeholder — landing page_ |
| Fictional demo | _Screenshot placeholder — `/demo`_ |
| Resume library | _Screenshot placeholder — signed-in resume library_ |

## Demo mode

Open **View demo** from the landing page or visit `/demo`. The page shows a
fictional resume for **Casey Rowan** using the reserved `.test` email domain.
It is a static, read-only example: it does not call the API, upload or persist
the sample, run an analysis, or contact an LLM. No scores or generated results
are represented as real output.

Use **Create your own account** to try the authenticated upload and resume
library flow. AI-backed API features require the operator to configure the
OpenAI environment variables.

## Local setup

### Prerequisites

- Python 3.12
- Node.js 22
- Docker Desktop with Docker Compose

From the repository root, create the environment file and set unique local
PostgreSQL and JWT secrets:

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Put the generated values in `.env` as `POSTGRES_PASSWORD` and `JWT_SECRET_KEY`.
Set `OPENAI_API_KEY` and `OPENAI_MODEL` to use resume upload parsing and other
AI-backed API features. Do not commit `.env`.

Start the database, apply migrations as a one-off step, then start the API and
frontend:

```powershell
docker compose up -d postgres
docker compose --profile tools run --rm migrate
docker compose up -d api frontend
```

Open <http://127.0.0.1:8080>. The API health endpoint is
<http://127.0.0.1:8000/api/v1/health>; API documentation is at
<http://127.0.0.1:8000/docs>. Compose binds published ports to loopback. The
database and uploaded files use named volumes.

To run the frontend and backend outside Compose, install the backend from
`backend` with `python -m pip install -e ".[dev]"`, start PostgreSQL separately,
then run `alembic upgrade head` followed by `uvicorn app.main:app --reload`
from `backend`. In another terminal,
run `npm ci` and `npm run dev` from `frontend`; Vite proxies `/api` to port
8000. Ensure `DATABASE_URL` points to the database and `JWT_SECRET_KEY` is set.

## Environment variables

Settings are read from the repository-root `.env` file or the process
environment. The Compose file passes the corresponding values to its services.

| Variable | Purpose | Default / requirement |
| --- | --- | --- |
| `POSTGRES_DB` | Compose PostgreSQL database | `careerpilot` |
| `POSTGRES_USER` | Compose PostgreSQL user | `careerpilot` |
| `POSTGRES_PASSWORD` | Compose PostgreSQL password | Required; choose a local value |
| `POSTGRES_PORT` | Host port for PostgreSQL | `5434` |
| `API_PORT` | Host port for the API | `8000` |
| `FRONTEND_PORT` | Host port for the frontend | `8080` |
| `DATABASE_URL` | Async SQLAlchemy connection URL | Local PostgreSQL URL; set for standalone backend |
| `JWT_SECRET_KEY` | Signs authentication tokens | Required; at least 32 characters |
| `ACCESS_TOKEN_TTL_MINUTES` | Access-token lifetime | `15` (maximum `30`) |
| `REFRESH_TOKEN_TTL_DAYS` | Refresh-token lifetime | `14` |
| `CORS_ORIGINS` | Comma-separated allowed browser origins | Empty by default; same-origin routing needs no CORS entry |
| `RESUME_STORAGE_PATH` | Directory for uploaded files | Backend local storage path; Compose uses `/app/var/resumes` |
| `OPENAI_API_KEY` | Credential for AI-backed operations | Required for AI features |
| `OPENAI_MODEL` | Configured model name | Required for AI features; no application default |
| `ANALYSIS_DAILY_LIMIT` | Per-user daily analysis/match limit | `5` |
| `ANALYSIS_SCORE_WEIGHTS` | JSON object for all six analysis categories | Equal weights by default |
| `TEST_DATABASE_URL` | Isolated database used by tests | Optional for unit tests; PostgreSQL required for E2E |

`ANALYSIS_SCORE_WEIGHTS` must include `skills`, `experience`, `projects`,
`education`, `achievements_and_impact`, and `clarity_and_formatting`; values
must be finite, non-negative, and not all zero.

## Testing

Backend checks, from `backend`:

```powershell
python -m pip install -e ".[dev]"
python -m ruff check .
python -m ruff format --check .
python -m mypy app --ignore-missing-imports
python -m pytest
```

The pytest configuration enforces at least 80% coverage across
`app.services`. Without `TEST_DATABASE_URL`, unit/API tests use an in-memory
SQLite database. To exercise them against PostgreSQL, set
`TEST_DATABASE_URL` to a dedicated database whose name ends with `_test` or
`_testing`; the fixture creates and drops its tables.

Create isolated test databases in the local PostgreSQL service:

```powershell
docker compose up -d postgres
docker compose exec postgres psql -U careerpilot -d postgres -c "CREATE DATABASE careerpilot_test;"
docker compose exec postgres psql -U careerpilot -d postgres -c "CREATE DATABASE careerpilot_e2e_test;"
```

Set `TEST_DATABASE_URL` to `careerpilot_test` before `python -m pytest` to run
the backend tests against PostgreSQL. Playwright end-to-end checks register an
account, upload and delete a resume, then exercise analysis, matching, and
generation through the API with a fake LLM client. Run them from `frontend`
with the separate E2E database:

```powershell
$env:TEST_DATABASE_URL = "postgresql+asyncpg://careerpilot:YOUR_PASSWORD@localhost:5434/careerpilot_e2e_test"
npx playwright install chromium
npm run test:e2e
```

Do not point tests at a development or production database.

Frontend checks, from `frontend`:

```powershell
npm ci
npm run lint
npm run test:run
npm run build
```

The optional fictional-resume evaluation calls the configured LLM and checks
score drift against fixed baselines plus whether returned evidence occurs
verbatim in the source text. From `backend`, set `OPENAI_API_KEY` and
`OPENAI_MODEL`, then run:

```powershell
python scripts/evaluate_resume_quality.py
```

## Deployment

Docker Compose is for local development. CI runs on pull requests to `main`;
it checks backend/frontend quality and tests, dependency vulnerabilities,
Docker image builds, and Terraform configuration. The CD workflow revalidates
on pushes to `main`, publishes immutable images to ECR, deploys dev, runs
smoke checks, and then targets production through the GitHub `production`
Environment.

Configure required production reviewers and branch protection in GitHub
repository settings; workflow YAML alone cannot enforce those policies. No
deployment is performed by this repository's Terraform validation job. Review
the [AWS setup and cost guide](infra/README.md) and Terraform plans before
provisioning resources.

## Known limitations

- Analysis, matching, company suggestions, and tailored-resume operations are
  exposed by the API, but the corresponding frontend workspace pages are
  placeholders rather than interactive result screens.
- AI-backed endpoints need a valid OpenAI key and configured model. Outputs
  can be imperfect; source evidence and human review remain important.
- ATS compatibility is a heuristic estimate, not a guarantee for any ATS
  vendor. OCR for scanned/image-only resumes is not implemented.
- Background analysis runs in-process and can be interrupted by an app restart.
  Authentication rate limits are process-local; they are not shared across
  multiple workers.
- Local resume storage is filesystem-backed. The current AWS design is a
  low-cost, single-host/single-AZ starting point; host replacement can lose
  local uploads. It is not a highly available deployment.
- The read-only demo is illustrative only; it does not run analysis or create
  sample records.
