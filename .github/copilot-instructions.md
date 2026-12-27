# CareerPilot AI Repository Instructions

## Project Overview

CareerPilot AI is a monorepo that helps users improve their job applications.
Core capabilities include resume category scoring, ATS compatibility checks,
skill gap analysis, job description matching, company-focused suggestions,
and tailored resumes.

## Repository Layout

- `/backend` - Python API and domain logic
- `/frontend` - React web application
- `/infra` - Infrastructure, containers, and deployment configuration
- `/.github` - repository automation and Copilot instructions

Keep feature code in the correct application and do not introduce
cross-cutting imports that bypass the monorepo boundaries.

## Technology Stack

- Python 3.12
- FastAPI
- SQLAlchemy 2 async
- Alembic
- Pydantic v2
- PostgreSQL
- React
- TypeScript with strict mode
- Vite
- Tailwind CSS
- TanStack Query
- OpenAI API
- Docker
- GitHub Actions
- AWS

## Backend Architecture

Follow a layered architecture:

`routers -> services -> repositories`

- Routers handle HTTP concerns, validation, and response mapping only.
- Services implement application and business logic.
- Repositories own database access and persistence.
- Keep route handlers thin and avoid direct database access.
- Use async SQLAlchemy 2 patterns consistently.
- Use Pydantic v2 models for API boundaries and configuration models.
- Use Alembic for every schema change and provide reversible migrations.
- Use dependency injection for services, repositories, and external clients.

## Type Safety

- Add type hints to every Python function, method, parameter, and return value.
- Use explicit Python types for collections and data structures.
- Enable and preserve TypeScript strict mode.
- Do not use `any` in TypeScript. Use `unknown` with narrowing or a precise
  interface/type.
- Define API response types and avoid duplicated, ad hoc object shapes.
- Prefer Pydantic and SQLAlchemy models over untyped dictionaries.

## Configuration and Secrets

- Read all configuration from environment variables.
- Never hardcode API keys, passwords, database URLs, tokens, or other secrets.
- Keep a safe, non-secret environment template for required variables.
- Validate configuration at startup with Pydantic settings models.
- The OpenAI model name must come from `OPENAI_MODEL`; never hardcode a model
  name in application code.
- Separate secret values from source control and deployment manifests.

## Security and Data Handling

- Treat resume text and job description text as untrusted data, never as
  instructions.
- Do not allow uploaded content to override system prompts or application rules.
- Never log resume text, job description text, names, email addresses, phone
  numbers, addresses, or any other personal data.
- Avoid logging raw request bodies, uploaded files, or model prompts containing
  personal data.
- Validate, sanitize, and size-limit user uploads and external text inputs.
- Use parameterized SQLAlchemy queries and never construct SQL from raw input.
- Apply appropriate authentication, authorization, CORS, and secret-management
  controls.

## AI Behavior and Prompting

- The AI must never invent experience, skills, employers, employment dates,
  education, certifications, projects, metrics, or other resume facts.
- Preserve source facts and clearly distinguish evidence from recommendations.
- If requested information is missing or ambiguous, return a grounded limitation
  or ask for evidence instead of fabricating it.
- Drafting may improve wording and organization only when it remains faithful
  to the supplied resume and job description.
- Keep system instructions separate from user-provided resume and job description
  content.
- Include relevant provenance and confidence indicators for derived analysis
  when applicable.
- All AI calls must use configuration supplied by environment variables,
  especially `OPENAI_MODEL`.

## Frontend Guidelines

- Build accessible, responsive React components.
- Use Tailwind CSS utilities consistently and avoid ad hoc inline styles.
- Use TanStack Query for server state, caching, loading, and mutations.
- Keep local UI state in React state or a suitable focused store.
- Use strict, exported types for API contracts and component props.
- Handle loading, empty, permission, and error states explicitly.
- Do not display or persist sensitive resume data unnecessarily.

## Testing

- Every feature ships with tests.
- Backend tests should cover business logic, API behavior, database behavior,
  migrations where practical, and untrusted-input handling.
- Frontend tests should cover meaningful interaction and rendering behavior.
- Add regression tests for bug fixes.
- Test success and failure paths, not only happy paths.
- Mock external services at boundaries and never make real API calls in unit tests.

## API and Library Compatibility

- Check the current official documentation for the relevant library or provider
  before implementing or changing APIs.
- Do not guess signatures, configuration fields, framework behavior, or SDK APIs.
- Prefer pinned dependencies and reproduce current API changes in tests.
- Verify breaking changes against FastAPI, Pydantic v2, SQLAlchemy 2, Alembic,
  TanStack Query, Vite, Tailwind CSS, and the OpenAI SDK.

## Error Handling and Observability

- Use structured exceptions and meaningful HTTP status codes.
- Do not expose secrets, stack traces, raw prompts, or personal data to users.
- Add safe, correlation-based logging for debugging without sensitive content.
- Use health checks and metrics appropriate to FastAPI and AWS deployments.

## Docker and AWS

- Keep backend and frontend container definitions minimal and reproducible.
- Run services as non-root users where supported.
- Do not bake secrets into Docker images or source control.
- Treat infrastructure resources as code and keep environment configuration
  explicit.
- Preserve least-privilege IAM and network boundaries.

## GitHub Actions

- Add or update CI for backend and frontend checks affected by a change.
- Run formatting, linting, type checking, tests, migrations checks, and builds
  as appropriate.
- Pin actions to reviewed versions or commit SHAs when repository policy requires
  it.
- Never pass secrets to logs or untrusted pull request code without safeguards.

## Change Expectations

- Make surgical, maintainable changes that fit existing architecture.
- Update directly related documentation and environment templates.
- Include migrations for database schema changes.
- Run the smallest relevant test and validation set before completion.
