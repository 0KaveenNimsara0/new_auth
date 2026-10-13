# Gmail delivery and email verification

Local accounts may log in before verification. Profile updates, password changes/recovery, logout, and the basic protected API remain available. Admin member lists, role lists and role changes require verified email, enforced by the API and reflected in the UI. Administrators can open My account to resend verification. The current session gains access after verification and a page reload. Keycloak SSO already requires provider-verified email.

## Configure Gmail locally

1. Enable Google 2-Step Verification, then create an [App Password](https://myaccount.google.com/apppasswords). Use that password, not your Google account password. Some managed accounts or Advanced Protection accounts cannot create App Passwords; see [Google's instructions](https://support.google.com/mail/answer/185833).
2. Copy `.env.smtp.example` to `.env.smtp`. This file is ignored by Git. Enter your full Gmail address in `SMTP_USERNAME` and `EMAIL_FROM`, and your App Password in `SMTP_PASSWORD` (without display spaces). Do not share this file or paste its contents into chat.
3. Enable the SMTP override after the regular and Keycloak files:

```powershell
docker compose -f docker-compose.yml -f docker-compose.oidc.yml -f docker-compose.smtp.yml build mail-worker
docker compose -f docker-compose.yml -f docker-compose.oidc.yml -f docker-compose.smtp.yml run --rm --no-deps mail-worker python -m app.infrastructure.check_smtp
docker compose -f docker-compose.yml -f docker-compose.oidc.yml -f docker-compose.smtp.yml up -d mail-worker
```

The checker validates the TLS connection and authentication without sending mail or displaying secrets. Only enable the worker after the check succeeds. Successful authentication alone does not prove inbox delivery.

Gmail uses `smtp.gmail.com`, port `587`, authenticated STARTTLS with certificate verification. See [Google's SMTP settings](https://support.google.com/mail/answer/7104828). The worker refuses incomplete credentials or authenticated plaintext SMTP. Missing credentials prevent Gmail startup; they do not silently fall back to Mailpit.

Register using an inbox you control, or use My account → Resend verification. Check that inbox (including spam), open the link and verify. Links currently point to `localhost:5173`, so open them on the machine running AuthForge. Public deployment requires the backend's `PUBLIC_URL` and HTTPS settings to be configured separately. No successful Gmail delivery is claimed until credentials are supplied and a message is received.

The worker sends any still-pending, unexpired outbox messages when enabled. Browser automation should run with Mailpit, not Gmail, because it creates disposable test addresses and retrieves messages from the local inbox.

To restore Mailpit:

```powershell
docker compose -f docker-compose.yml -f docker-compose.oidc.yml up -d --force-recreate mail-worker
```

## Keycloak emails are configured separately

The SMTP override changes AuthForge's verification/reset emails only. Keycloak's realm currently sends its own SSO emails to Mailpit. To use Gmail for SSO too, open the Keycloak admin console, select the `authforge` realm, then Realm settings → Email. Configure host `smtp.gmail.com`, port `587`, your Gmail From address, authentication enabled, username and App Password, STARTTLS on and SSL off; save and test the connection. Enter credentials directly in the admin UI. Reimporting the realm JSON does not update an existing realm; do not reset the realm database to change SMTP.

Keep Keycloak on Mailpit when running the Selenium suite.
