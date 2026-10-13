# AuthForge

A reusable FastAPI + React authentication starter with PostgreSQL-backed browser sessions, Argon2id passwords, recovery email, server-enforced permissions, and optional OIDC login through a local Keycloak provider. AuthForge is an OIDC client; Keycloak supplies the identity provider.

For **Continue with SSO**, use the [local Keycloak setup guide](docs/keycloak.md). Existing email/password login remains available.

## Run locally

Prerequisites: Docker Compose. Copy `.env.example` to `.env`, generate a strong random `POSTGRES_PASSWORD`, and put the same URL-safe password into `DATABASE_URL`. Then:

```sh
docker compose up --build -d
```

Open http://localhost:5173. Read verification/reset emails in Mailpit at http://localhost:8025. API docs: http://localhost:8000/docs. PostgreSQL is bound to localhost port 55432. Compose is a local-development configuration, with HTTP cookies permitted only for local development.

Register an account, sign in, click **Test protected API**, edit your profile, and sign out. Verification is shown on the dashboard; baseline sign-in is allowed before verification. Applications should require verified email for sensitive workflows.

Member administration requires a verified email; ordinary login, profile and password recovery remain available before verification. For real email delivery, follow the [Gmail SMTP setup](docs/gmail.md). The default stack keeps Mailpit for automated testing.

To bootstrap an administrator, register the intended operator normally, then run:

```sh
docker compose exec backend python -m app.infrastructure.admin your-email@example.com admin
```

Sign in again after role changes. There are no seeded credentials.

## Develop without building application containers

Python 3.12+ and Node 22.12+ are required. From `backend`, run `uv sync --frozen`. From `frontend`, run `npm ci`. Start `docker compose up -d postgres mailpit`. Make the root `.env` variables available to the backend process, or copy `.env` to `backend/.env` and run these from `backend`:

```sh
uv run alembic upgrade head
uv run uvicorn app.main:app --port 8000 --no-proxy-headers --loop app.infrastructure.runtime:uvicorn_loop_factory
# A separate terminal, also from backend:
uv run python -m app.infrastructure.mail
# Frontend terminal:
npm run dev
```

The Vite proxy forwards `/api` to port 8000. Use localhost:5173 consistently for the configured Origin allowlist.

## Validate

```sh
# backend
uv run pytest -q
uv run ruff check app tests
uv run ruff format --check app tests
uv run mypy app
# frontend
npm run lint
npm run build
npx playwright install chromium
npm run test:e2e
```

By default, backend tests use an in-memory SQLite database for speed. Set `TEST_DATABASE_URL` to an **expendable** PostgreSQL database to run the same suite on PostgreSQL; tests drop and recreate its application tables. `scripts/check_postgres.py` runs migrations on the development DB and tests on the separate `authforge_test` database. Create that database first with `docker compose exec postgres createdb -U authforge authforge_test`. Browser tests require both live application servers and PostgreSQL; they register a uniquely named account.

See [architecture](docs/architecture.md), [configuration and integration](docs/integration.md), [security decisions](docs/security.md), [OIDC roadmap](docs/oidc-roadmap.md), [dependency research](docs/dependencies.md), and [actual implementation progress](PROGRESS.md).
