# Centralized identity roadmap

Update: [local Keycloak integration](keycloak.md) now implements standards-based OIDC login for AuthForge. Keycloak is the authorization server; AuthForge remains a relying party. The cross-language integrations, identity migration and global logout work below remain a roadmap.

Authlib provides maintained OAuth/OIDC client support, including Starlette/FastAPI integrations and HTTPX clients. Its authorization-server building blocks require framework-specific implementation and substantial protocol/security work. They are not a turnkey FastAPI identity provider. Evaluate a supported identity product first: Keycloak is a self-hosted candidate with OIDC endpoints and client management; a managed OIDC provider is another option when operations and support requirements favor it. Authlib remains suitable for a Python relying-party adapter. Recheck current versions, advisories, licensing, deployment cost, identity migration support and conformance results before choosing.

All clients use Authorization Code + PKCE (S256), exact registered callback URLs, random state and OIDC nonce. Confidential backends keep client secrets server-side; browser applications use their supported backend/BFF, which establishes a local HttpOnly session. Python, Django, Spring Boot and Node clients never import AuthForge Python modules or access its identity database.

Discovery loads issuer metadata from a pinned, trusted HTTPS issuer. JWKS comes from that issuer's advertised URI with bounded caching and rotation handling. Validate signature with an explicit algorithm allowlist, exact issuer, intended audience, expiration and applicable nonce/authorized-party claims. Never accept an arbitrary token-provided key URL. ID tokens establish client authentication context; access tokens authorize a resource server. Do not send ID tokens as API authorization tokens. Use opaque-token introspection where the provider requires it.

Map local users by `(issuer, subject)`, not email alone. Application roles and permission policy stay application-scoped; provider claims are only accepted from configured issuers and explicitly mapped. Client registration is an operator workflow with restricted redirect URIs, allowed scopes, logout URLs and credential rotation. Avoid unrestricted dynamic registration.

Local logout clears the app session. Provider logout and federated/back-channel logout support vary; signing out one app does not automatically revoke all API access tokens or every other app session. Define and test these semantics before promising global logout.

Migration requires a verified ownership/linking process, explicit conflict resolution and audit history. Do not auto-link accounts just because email claims match. Evaluate whether the selected provider supports importing Argon2id parameters; otherwise require an authenticated migration flow or password reset. Do not export password hashes to clients.

Integration delivery plan:

1. Run a supported provider and register separate FastAPI, Spring Boot and Node clients.
2. Add Authlib Starlette client integration to FastAPI and Django's supported OIDC integration; preserve local app session/CSRF protections.
3. Spring Boot: configure Spring Security `oauth2Login` for browser sessions and resource-server JWT validation for APIs, pin issuer and audience, map `(iss, sub)` to local users and map scopes explicitly. Use the framework's CSRF protection.
4. Node: integrate a maintained OIDC relying-party library through a backend; register exact callbacks and establish server sessions. Next.js/React use their backend session, not tokens in localStorage.
5. Test login across apps, PKCE/state/nonce rejection, wrong issuer/audience, signing key rotation, session expiry, account linking and logout behavior against the real provider.
6. Publish runnable provider-backed examples only after those tests pass. The current repository includes a local second-FastAPI example; Java and Node are plans, not working SSO samples.

Sources: [Authlib Starlette client](https://docs.authlib.org/en/stable/client/starlette.html), [Authlib server framework integrations](https://docs.authlib.org/en/stable/), [Keycloak OIDC endpoints](https://www.keycloak.org/securing-apps/oidc-layers).
