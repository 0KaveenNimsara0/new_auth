# Branches and Selenium acceptance tests

Latest completed validation: [2026-10-13 acceptance report](test-report.md).

`development` contains the application and reusable Selenium harness. Merge it into `testing` before acceptance checks. Both branches were initially created from application commit `ad4f918`; no existing work was discarded.

```sh
git switch testing
git merge development
```

Start the full Docker stack using `docs/keycloak.md`. From `backend`, install `uv sync --extra oidc --group browser`. From the repository root on Windows:

```powershell
.\backend\.venv\Scripts\python.exe -m pytest tests/selenium -v --browser chrome --allow-admin-bootstrap --junitxml=test-results/selenium-chrome.xml
```

On Unix use `backend/.venv/bin/python`. Change `--browser chrome` to `--browser edge` to test Microsoft Edge. Selenium Manager resolves the matching driver; its first run needs network access. Each test uses a fresh, headless browser and isolated profile. Defaults: `E2E_URL=http://localhost:5173`, `MAILPIT_URL=http://127.0.0.1:8025`.

Coverage: registration/login/logout, persistent sessions, protected API/routes, profiles, mobile overflow, verification email/resend/replay, password reset/change, CSRF and admin permission denial, member listing/pagination/role changes, and real Keycloak registration/verification/login/session reuse.

The admin test creates a uniquely named test account and promotes only that account through the project's operator CLI. `--allow-admin-bootstrap` explicitly enables this local fixture; otherwise it is skipped. Test accounts and messages remain in the development database/inbox. Do not run against production.

Run `scripts/check_postgres.py` using the backend interpreter for additional policy, expiry, rate-limit, session-replay and signed-token checks against the separate expendable `authforge_test` database. README documents lint, types and build checks.

JUnit results and failure screenshots go into ignored `test-results/`. Coverage of the implemented workflows is not a claim to test every possible input, deployment or attack, and is not a penetration test or production certification.
