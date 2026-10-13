# Dependency evaluation

Official documentation was inspected before installation:

- [FastAPI release notes](https://fastapi.tiangolo.com/release-notes/) and [version guidance](https://fastapi.tiangolo.com/deployment/versions/): Pydantic v2 and modern Python support.
- [SQLAlchemy async documentation](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html): SQLAlchemy 2.0 async session boundaries.
- [pwdlib reference](https://frankie567.github.io/pwdlib/reference/pwdlib/): recommended Argon2 password hasher.
- [Starsessions repository](https://github.com/alex-oleshkevich/starsessions): server-side stores, cookie settings and session lifecycle. Installed source was also inspected because the main branch differs from release 2.2.1.
- [limits storage documentation](https://limits.readthedocs.io/en/stable/storage.html): shared limiting options. PostgreSQL counters keep this starter to one datastore; limits supplies rule parsing.
- [Vite requirements](https://vite.dev/guide/) and [shadcn Vite setup](https://ui.shadcn.com/docs/installation/vite): React/TypeScript, Tailwind Vite plugin and local component customization.
- [Authlib HTTP clients](https://docs.authlib.org/en/stable/oauth2/client/http/index.html) and [Keycloak OIDC integration](https://www.keycloak.org/securing-apps/oidc-layers): roadmap evaluation.

Backend resolution selected FastAPI 0.143.0, SQLAlchemy 2.0.54, Pydantic 2.14.1, pwdlib 0.3.1, Starsessions 2.2.1, psycopg 3.3.6 and Alembic 1.20.0. `uv.lock` and `package-lock.json` are the exact reproducibility records. Stable package ranges are bounded by compatible major versions; no prerelease installation was requested. Runtime checks use Python 3.14 locally; CI and Docker use Python 3.12. Compatibility is demonstrated by tests/builds, not inferred solely from documentation.

Starsessions is a smaller project with a release cadence that deserves continued review; re-evaluate maintenance and security advisories before deployment. The SQL store implements persistence and revocation semantics, not a new cookie cryptographic protocol. Shadcn's locally owned Button pattern uses Radix Slot, CVA and Tailwind; no CLI registry is needed at runtime.

OIDC follow-up: the optional integration now requires Authlib >=1.8 (tested 1.8.0) and uses joserfc token-validation errors from that release. The lockfile includes HTTPX as an OIDC runtime dependency. Local Keycloak is pinned to stable 26.8.0, verified against its official downloads page. Authlib currently emits an HTTPX-to-HTTPX2 deprecation notice; this is an upstream migration notice, with functional token and browser tests passing on the locked dependencies.
