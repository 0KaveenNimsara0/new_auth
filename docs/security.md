# Security decisions and deployment limits

Passwords use pwdlib's recommended Argon2id configuration, executed off the event loop. Passwords are 12–128 characters for creation/change, with no trimming or composition tricks. Login performs a dummy Argon2 check for unknown users. Registration and recovery return generic responses; duplicate registration also performs hashing. This reduces enumeration but does not guarantee timing indistinguishability for recovery/database operations. Do not claim formal resistance to statistical timing attacks.

Starsessions manages opaque random identifiers and HttpOnly, SameSite=Lax cookies. Only development allows HTTP. Production uses a Secure `__Host-authforge` cookie with path `/` and no Domain. Session keys are SHA-256 digests in PostgreSQL; the browser has only an opaque identifier. Session payloads stay on the server. Password/role changes increment a version checked on every authenticated request. Sessions have an absolute 8-hour lifetime by default.

The installed Starsessions 2.2.1 does not remove the old identifier on regeneration; the adapter explicitly revokes it before login rotation. Revoked rows remain as tombstones so a racing response cannot recreate a logged-out session. Session writes never extend expiry. Revocation cannot recall an already-authorized in-flight operation. No browser localStorage token and no browser JWT are used.

CSRF uses a cryptographically random server-session synchronizer token, constant-time comparison and explicit Origin allowlist checks, including login and registration. CORS uses explicit origins and credentials. No homegrown signature/encryption protocol is implemented. Token randomness and hashing use Python standard cryptographic primitives; password hashing and session lifecycle use dedicated packages.

Rate limiting uses limits' rule parser with atomic PostgreSQL fixed-window counters (60 IP requests/minute across sensitive routes, 10 account attempts/minute). These counters work across processes. Fixed windows allow boundary bursts; account buckets can be deliberately exhausted. Production should add ingress limits, abuse monitoring and account recovery support. Protect request body size at the proxy. The Vite development proxy hides browser IP; production trusted-proxy settings need deployment-specific configuration.

Recovery tokens expire after 30 minutes, are stored only as digests in the token table and are atomically consumed once. Email outbox bodies necessarily contain links until delivered; restrict database/backups access and encrypt disks. The worker deletes sent messages and discards messages older than 30 minutes. URLs use fragments so tokens do not appear in HTTP request logs; React removes the fragment from browser history on load. No credentials or token bodies are logged.

Audit events cover signup, successful/failed login, logout, profile changes, role changes, verification and password changes/reset. Audit rows are not tamper-evident; export to restricted central storage and define retention before production. There is no MFA, breached-password feed, device-session UI, account lock review, or automated anomaly detection yet.

The SMTP outbox is real and retries failures; it is not a mock email service. Mailpit is development-only. Configure authenticated TLS SMTP in production. Deployment must provision HTTPS, backups, database least privilege, monitoring, secret rotation and request limits. Compose is not a production deployment manifest.

Run scheduled cleanup for expired tokens and rate limits. Session tombstones should be retained at least longer than the maximum lifetime and maximum in-flight request duration; no automatic session cleanup is enabled to avoid premature resurrection. Choose retention and add bounded cleanup appropriate to deployment volume.

Authlib is used by the optional Keycloak OIDC integration. It validates ID tokens and establishes local sessions; provider tokens are discarded afterward. No token-minting endpoint or fake discovery endpoint exists in AuthForge. See `keycloak.md` for provider-session and logout limitations.

Local login is allowed before email verification. All member administration endpoints require verified email in addition to role permissions. Profile changes, password changes/recovery and basic authenticated access remain available. Authenticated SMTP requires STARTTLS; the optional Gmail override reads credentials from ignored `.env.smtp`. Keycloak maintains its own SMTP configuration.
