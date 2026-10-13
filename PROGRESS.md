# AuthForge implementation

Plan: (1) establish configuration and package boundaries; (2) deliver PostgreSQL registration, login, server sessions and React dashboard; (3) add verification, recovery, profile and authorization; (4) expose reusable components and a second application; (5) validate with tests, lint, types, browser tests, Docker and CI; (6) document standards-based OIDC migration without claiming SSO.

Initial inspection: empty workspace. Python 3.14, Node 24 and uv available. Docker CLI installed but Docker daemon is stopped. PostgreSQL integration execution depends on a running database.

## Phase 1 — implemented
Created the installable backend project, React/Vite project, configuration, architecture boundaries, PostgreSQL schema, Alembic migration, Docker Compose and dependency locks. Official package documentation and installed session-library code were reviewed. Docker was started; PostgreSQL uses local port 55432 because Windows rejected 5432.

## Phase 2 — implemented and verified
Registration, login, server-side session storage, rotation, protected API, React provider/route guards, dashboard and logout are implemented. The PostgreSQL suite and Chromium browser flow pass. PostgreSQL testing identified a Windows selector-loop requirement and an IPv6 localhost connection problem; explicit loop factories and the bound 127.0.0.1 address fixed both.

## Phase 3 — implemented
Verification, transactional email outbox and SMTP worker, single-use password reset, change password, profile management, roles, server permission dependencies and admin member management are implemented. Tests cover expiration, replay rejection, session revocation, CSRF and safe responses.

## Phase 4 — local integration delivered
App factory, configurable roles/origins/branding/redirects, React auth exports, operator role bootstrap and second FastAPI example provided. Python distribution metadata exists; publishing under a collision-free import namespace and a standalone React package remain future packaging work.

## Phase 5 — local validation completed

- Backend: 13 tests passed on SQLite and 13 passed on real PostgreSQL (9.41 seconds for PostgreSQL).
- Ruff checks/formatting and strict mypy passed across the backend application.
- React TypeScript production build and ESLint passed.
- Docker images built successfully using Python 3.12 and Node 24; all five services started.
- Alembic initial migration applied successfully to PostgreSQL.
- Chromium: one complete end-to-end test passed (3.7 seconds), covering registration, login, protected API, reload persistence, profile update, logout and protected-route redirect.
- Desktop login/dashboard and mobile login screenshots generated; login layouts inspected and mobile overflow assertion passed.
- Real SMTP delivery confirmed: Mailpit received the browser test's verification message.
- CI workflow added; GitHub-hosted execution is not verified locally.

Remaining limits: no integrated OIDC provider/SSO; standalone package publishing deferred; production HTTPS/proxy/SMTP/retention/monitoring require deployment configuration. MFA, session-device management, breached-password checks and timing-resistant recovery handling are not implemented. See `docs/security.md`.

Local services remain running at http://localhost:5173 (app), http://localhost:8000/docs (API) and http://localhost:8025 (development inbox). Generated development database credentials live only in ignored `.env`. Stop services with `docker compose stop`.

## Phase 6 — design delivered, provider integration deferred
OIDC standards, Authlib/provider evaluation, Spring Boot and Node/Django integration plans, identity mapping/linking and logout limitations documented. No OIDC authorization server or cross-language SSO is implemented or claimed.
