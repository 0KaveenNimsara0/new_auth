"""Validate SMTP connectivity/authentication without sending an email or printing secrets."""

import asyncio

import aiosmtplib

from app.config.settings import Settings
from app.infrastructure.runtime import loop_factory


async def check() -> None:
    settings = Settings()
    async with aiosmtplib.SMTP(
        hostname=settings.smtp_host,
        port=settings.smtp_port,
        start_tls=settings.smtp_start_tls,
        validate_certs=True,
        timeout=15,
    ) as smtp:
        if settings.smtp_username and settings.smtp_password:
            await smtp.login(settings.smtp_username, settings.smtp_password)
    print("SMTP connection and authentication succeeded. No email was sent.")


if __name__ == "__main__":
    try:
        asyncio.run(check(), loop_factory=loop_factory)
    except Exception as exc:  # noqa: BLE001 -- avoid exposing credentials in diagnostic output
        print(f"SMTP check failed ({type(exc).__name__}). Check local settings/provider access.")
        raise SystemExit(1) from None
