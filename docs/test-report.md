# Selenium acceptance report — 2026-10-13

Tested application merge: `73d454d` on `testing`, incorporating `development` commit `70bbb05`. Both branches began at the existing application commit `ad4f918`; all existing application changes are included. Branches are local.

## Results

| Check | Result |
| --- | --- |
| Selenium / Chrome | 7 passed, 63.61 seconds |
| Selenium / Edge | 7 passed, 69.13 seconds |
| PostgreSQL backend regression | 23 passed, 15.52 seconds |
| Backend Ruff and formatting | Passed |
| Backend strict mypy | Passed, 19 source files |
| Frontend ESLint | Passed |
| Frontend TypeScript / Vite production build | Passed |
| Docker application rebuild | Passed |

The browser suite uses the running local Docker stack, PostgreSQL, real SMTP messages captured by Mailpit, and the local Keycloak provider. It covers registration, login/logout, persistent sessions, profile changes, protected routes/API, mobile overflow, verification resend and single-use links, password reset/change, CSRF rejection, admin permission denial, member pagination and role changes, and Keycloak registration, email verification and SSO session reuse.

Email verification is present and exercised end to end. Local password accounts can sign in before verification; Keycloak identities require verified email. Development emails arrive in Mailpit, not an external inbox.

## Regressions fixed before the passing run

- Opening a replacement verification link in the same tab now updates the form token and clears stale feedback.
- An administrator changing their own role now refreshes authentication immediately, allowing the revoked session to return to login correctly.

Both fixes and the reusable Selenium suite were committed on `development` and merged into `testing` before validation. See [testing.md](testing.md) for repeatable commands. JUnit XML and failure screenshots are stored under ignored `test-results/`.

## Scope

These results cover the implemented local workflows, not every possible input or deployment. Production email delivery, production HTTPS/proxy configuration, load testing, penetration testing, cross-application SSO, and provider-wide logout were not validated. The backend run emitted an upstream Authlib HTTPX deprecation warning without failures. Disposable test accounts and messages remain in the local databases and Mailpit inbox.
