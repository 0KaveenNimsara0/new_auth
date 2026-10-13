# GitHub continuous integration

The `AuthForge checks` workflow runs on pushes, pull requests and manual dispatch. It has three checks: `validate`, `selenium (chrome)` and `selenium (edge)`.

- Validation runs backend lint/format/types, PostgreSQL tests, an Alembic upgrade/downgrade/upgrade cycle, frontend ESLint and a production build.
- Each browser job starts an isolated Docker stack with PostgreSQL, the SMTP worker, Mailpit and Keycloak. All seven Selenium scenarios run, including administrator bootstrap and verified-email restrictions.
- Chrome runs headless. Edge runs under Xvfb (a virtual display). A local data-page probe checks renderer readiness before application tests; CI Edge gets at most two startup attempts if that probe fails. Both browsers exercise the same suite without application-test retries or skipped scenarios.
- CI generates disposable database/provider credentials. It does not use `.env.smtp` or Gmail, and does not send real emails.
- Browser JUnit reports and failure screenshots are retained as artifacts for seven days. Jobs have timeouts; service readiness failures fail the job. Containers and volumes are removed afterward.

Use GitHub → Actions → AuthForge checks to inspect results. Merge `development` into `testing` and push both branches to validate each revision. Passing CI does not deploy the application. Staging deployment still requires a selected server/hosting provider, domain and deployment secrets.
