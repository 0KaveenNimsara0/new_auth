# Configuration, API and reuse

`Settings` reads environment variables and `.env` from the working directory. JSON-valued settings use JSON, e.g. `ROLES={"member":["profile:read"],"admin":["profile:read","users:read","users:manage"]}`. Configure `DEFAULT_ROLE`, `BRAND_NAME`, `LOGIN_REDIRECT` (local path), `ALLOWED_ORIGINS`, `ALLOWED_HOSTS`, `PUBLIC_URL`, `SESSION_SECONDS` and `DATABASE_URL` per application. `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_START_TLS` and `EMAIL_FROM` configure mail delivery. Credentials belong in a secret manager/environment, never source control.

Production requires `ENVIRONMENT=production`, `COOKIE_SECURE=true`, HTTPS `PUBLIC_URL`, HTTPS-only origins and SMTP STARTTLS. Terminate HTTPS at a trusted proxy and configure trusted proxy addresses explicitly if using forwarded headers. The starter defaults to ignoring forwarded headers. If your proxy hides all clients behind one IP, the per-IP limiter groups them; configure trusted forwarding before deployment.

OpenAPI at `/docs` and `/openapi.json` provides schemas. All modifying `/api` routes require an allowed `Origin` and `X-CSRF-Token` obtained from `/api/auth/csrf` in the same cookie session.

| Method | Path | Purpose |
|---|---|---|
| GET | /api/config | Public UI configuration |
| GET | /api/auth/csrf | Initialize CSRF/session |
| POST | /api/auth/register | Generic 202 registration |
| POST | /api/auth/login | Rotate session and authenticate |
| POST | /api/auth/logout | Revoke current session |
| GET | /api/auth/me | Current public user |
| PATCH | /api/auth/profile | Update own display name |
| POST | /api/auth/change-password | Verify old password and revoke sessions |
| POST | /api/auth/request-reset | Generic 202 recovery request |
| POST | /api/auth/reset | Consume token; change password |
| POST | /api/auth/request-verification | Generic 202 email request |
| POST | /api/auth/verify | Consume verification token |
| GET | /api/protected | Require profile:read |
| GET | /api/admin/users | Require users:read; bounded pagination |
| GET | /api/admin/roles | Configured role names |
| PUT | /api/admin/users/{id}/role | Require users:manage; revoke target sessions |

Install the local backend package with `pip install ./backend`. `from app.main import create_app` returns a configured FastAPI application; mount additional routers there and protect them with `Depends(require_permission("invoices:read"))`. See `examples/second-fastapi/main.py`. Add `invoices:read` to appropriate roles and configure a separate database and origins for an independent application. Run its migrations as part of deployment. Sharing the same identity tables/cookie is not the future cross-language integration model.

Package metadata uses `authforge-fastapi`, but the import namespace is currently `app`; rename it to `authforge` before publishing to avoid collisions with host applications. This is local reusable source, not a published package. The factory currently wires SQLAlchemy directly; an existing application's database can be configured by URL. Reusing its existing sessionmaker requires adapting the composition root.

Client-side route guards improve navigation; backend permissions are authoritative. Unknown roles have no permissions. New users receive the configured default role; never give it administrative permissions. There is no wildcard permission. Verification is independent from roles; require `user.verified` in sensitive application dependencies.
