# Architecture and patterns

Dependencies point inward: presentation → application → domain. Infrastructure implements repository, password-hashing and transaction contracts. Domain modules use only Python standard-library types. The application service owns business rules; the HTTP layer owns cookies, CSRF, request validation and status codes. `create_app(Settings(...))` is the composition root.

Patterns used: Repository hides persistence behind `UserRepository`; Unit of Work makes user, token, outbox and audit changes atomic; adapters implement SQL repositories, Argon2 and SMTP; FastAPI dependency injection scopes one application service/transaction per request; Factory builds configured application instances; `AuthService` is a small facade of named authentication operations; the authorization policy is `permits`, with configured permission maps as the policy strategy. There is no generic CRUD framework or abstract factory hierarchy.

```mermaid
flowchart LR
  React --> HTTP[FastAPI presentation]
  HTTP --> Application[AuthService / use cases]
  Application --> Domain[User, policy, repository contracts]
  Infrastructure[SQLAlchemy, Argon2, mail] --> Domain
  Infrastructure --> Ports[Application ports]
```

Registration, authentication, current user, password change, password reset request/redemption and role assignment live in `application/services.py`. Logout clears the presentation-layer session and emits an audit event. CheckPermission is the pure domain policy. Profile edits use a locked user row. Each request commits before response generation; exceptions roll back. Login failure audits commit intentionally before returning the generic error.

```mermaid
erDiagram
  USERS ||--o{ TOKENS : owns
  USERS ||--o{ AUDIT_EVENTS : actor
  USERS ||--o{ SESSIONS : "logical JSON reference"
  USERS { string id PK string email UK string password_hash string role bool verified bool active int session_version }
  SESSIONS { string id PK bytes data datetime expires }
  TOKENS { string digest PK string user_id string purpose datetime expires }
  AUDIT_EVENTS { string id PK string actor string action datetime created }
  EMAIL_OUTBOX { string id PK string recipient string subject string body datetime created }
  RATE_LIMITS { string key PK int count datetime expires }
```

Roles and permissions are deployment configuration, not database tables. Relationships shown are logical; session JSON and audit actors deliberately are not foreign keys. This permits historical audit retention. User deletion is not exposed.

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as FastAPI
  participant D as PostgreSQL
  B->>A: GET /api/auth/csrf
  A->>D: Create anonymous session
  A-->>B: HttpOnly cookie + CSRF token
  B->>A: POST login (Origin, CSRF, credentials)
  A->>D: Find user
  A->>A: Verify Argon2id hash
  A->>D: Revoke old session; persist new session
  A-->>B: Rotated cookie + public user
  B->>A: GET /api/protected + cookie
  A->>D: Load session, user and current version
  A->>A: Check permission
  A-->>B: Protected response
  B->>A: POST logout + CSRF
  A->>D: Revoke session
  A-->>B: Expire cookie
```

Recovery: request → atomic token digest + email outbox → SMTP worker → fragment link → CSRF-protected redemption → atomic DELETE RETURNING → password update and session-version increment. A second redemption fails. Worker delivery is at least once: an SMTP success followed by a transaction failure can produce a duplicate email.
