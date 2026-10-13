# Local Keycloak login

AuthForge now has an OIDC relying-party integration with a real Keycloak provider. Keycloak runs as a separate service with its own PostgreSQL database. Existing local password accounts continue to work; they are not automatically imported or linked.

## Start

From the repository root:

```sh
python scripts/setup_oidc.py
docker compose -f docker-compose.yml -f docker-compose.oidc.yml up --build -d
```

Open http://localhost:5173/login and click **Continue with SSO**. On Keycloak's page choose **Register** to create an SSO identity. Confirm its email using the development inbox at http://localhost:8025, then choose a password on Keycloak's **Update password** screen. The browser returns to the AuthForge dashboard. Use a different email from an existing local account: automatic email-based account linking is deliberately rejected.

Keycloak admin console: http://localhost:8080/admin/ . Username: `authforge-admin`. The generated bootstrap password is `KEYCLOAK_ADMIN_PASSWORD` in the ignored root `.env`; it is not printed by setup. Create a permanent named administrator and retire the temporary bootstrap administrator when moving beyond local evaluation. No preset user password is committed.

## Behavior

- Authorization Code + PKCE S256 through Authlib; confidential client authentication, state, nonce, pinned issuer, audience, expiration and RS256 signature checks against the provider JWKS.
- The login attempt expires after five minutes. Successful callbacks rotate the local session. Access and ID tokens are discarded after login and never enter browser storage.
- Only identities with a verified provider email can establish an AuthForge session. Local password users retain the existing optional-verification behavior.
- Mapping uses `(issuer, subject)` in `external_identities`. New SSO users receive only the configured default role. Provider roles cannot grant AuthForge administration.
- SSO-only accounts cannot sign in with a local password or reset one through AuthForge. The account page links to Keycloak for password and session management.
- **Sign out** ends the AuthForge session. The provider session remains, so **Continue with SSO** can sign you back in without another password prompt. To end it, use **Manage SSO account** and sign out in Keycloak. Back-channel/global logout is not implemented; provider disable/logout does not revoke an already-issued local session immediately.
- Existing local accounts are never silently merged with SSO identities. An audited account-linking workflow and identity migration remain future work.

`docker-compose.oidc.yml` is explicitly a local development setup: HTTP, `start-dev`, SMTP to Mailpit, realm registration enabled and `sslRequired=none`. For production use a supported hardened Keycloak deployment, HTTPS, real SMTP, proper administrator lifecycle and secret management. AuthForge rejects HTTP issuer URLs and development backchannel rewriting in production mode.

The backend's `OIDC_BACKCHANNEL=http://keycloak:8080` only handles Docker networking: discovery, token exchange and JWKS requests go to that internal host while the public issuer remains `http://localhost:8080/realms/authforge`. Issuer claims are never rewritten. Discovery endpoints are restricted to the configured issuer path. Keep `OIDC_BACKCHANNEL` empty outside the local Docker topology.

The realm JSON is imported only on first startup. Changing its client secret or settings later does not update an existing realm. Update the existing client through the admin console and change the backend secret together; do not delete the database to rotate credentials.

## Verification

Install backend extras with `uv sync --extra oidc`. Run backend checks as in the main README. Run the real provider browser test from `frontend` with `MAILPIT_URL=http://127.0.0.1:8025` and `TEST_SSO=1` in the environment:

```sh
npm run test:e2e -- tests/oidc.spec.ts
```

The test creates an SSO user, reads the real verification email, signs in through the provider, reaches a protected API, and verifies provider-session reuse after local logout. This validates this application's OIDC login; separate Java/Node applications and global logout are not yet integration-tested.

Version selection: [Keycloak downloads](https://www.keycloak.org/downloads) reported stable 26.8.0. [Official container instructions](https://www.keycloak.org/server/containers) document realm import and development-mode limitations. [Authlib's Starlette client](https://docs.authlib.org/en/v1.6.1/client/starlette.html) documents the OIDC callback flow; installed Authlib 1.8.0 source was checked for token validation and state handling.
