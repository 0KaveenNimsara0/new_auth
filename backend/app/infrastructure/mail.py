"""Run `python -m app.infrastructure.mail` as a separate process."""

import asyncio
import logging
from datetime import timedelta
from email.message import EmailMessage

import aiosmtplib
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config.settings import Settings
from app.infrastructure.database import EmailRow, now
from app.infrastructure.runtime import loop_factory


async def run() -> None:
    settings = Settings()
    engine = create_async_engine(settings.database_url)
    factory = async_sessionmaker(engine)
    try:
        while True:
            try:
                async with factory.begin() as db:
                    await db.execute(
                        delete(EmailRow).where(EmailRow.created < now() - timedelta(minutes=30))
                    )
                    row = await db.scalar(
                        select(EmailRow)
                        .order_by(EmailRow.created)
                        .with_for_update(skip_locked=True)
                        .limit(1)
                    )
                    if row:
                        message = EmailMessage()
                        message["From"], message["To"] = settings.email_from, row.recipient
                        message["Subject"] = row.subject
                        message.set_content(row.body)
                        await aiosmtplib.send(
                            message,
                            hostname=settings.smtp_host,
                            port=settings.smtp_port,
                            username=settings.smtp_username,
                            password=settings.smtp_password,
                            start_tls=settings.smtp_start_tls,
                            timeout=10,
                        )
                        await db.delete(row)
            except Exception:  # noqa: BLE001 -- worker must retry infrastructure failures
                # Do not log mail bodies, credentials, links, or recipients.
                logging.getLogger(__name__).error("Email delivery failed; retrying")
            await asyncio.sleep(2)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run(), loop_factory=loop_factory)
