"""Explicit operator-only bootstrap: python -m app.infrastructure.admin EMAIL ROLE."""

import argparse
import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config.settings import Settings
from app.infrastructure.database import SQLUnitOfWork
from app.infrastructure.runtime import loop_factory


async def promote(email: str, role: str) -> None:
    settings = Settings()
    if role not in settings.roles:
        raise SystemExit("Unknown configured role")
    engine = create_async_engine(settings.database_url)
    try:
        async with SQLUnitOfWork(async_sessionmaker(engine)) as uow:
            user = await uow.users.by_email(email.casefold())
            if not user:
                raise SystemExit("Register the user first")
            user.role = role
            user.session_version += 1
            await uow.users.save(user)
            await uow.audit("operator.role_assigned", user.id)
            await uow.commit()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("role")
    args = parser.parse_args()
    asyncio.run(promote(args.email, args.role), loop_factory=loop_factory)
