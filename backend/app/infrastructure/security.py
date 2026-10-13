import hashlib
from datetime import timedelta

from anyio import to_thread
from limits import parse
from pwdlib import PasswordHash
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starsessions.stores import SessionStore

from app.infrastructure.database import RateRow, SessionRow, now


class ArgonHasher:
    def __init__(self) -> None:
        self.engine = PasswordHash.recommended()

    async def hash(self, password: str) -> str:
        return await to_thread.run_sync(self.engine.hash, password)

    async def verify(self, password: str, encoded: str) -> bool:
        return await to_thread.run_sync(self.engine.verify, password, encoded)


class SQLSessionStore(SessionStore):
    """Persist Starsessions data; retain revoked rows to block racing writes."""

    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self.factory = factory

    @staticmethod
    def digest(session_id: str) -> str:
        return hashlib.sha256(session_id.encode()).hexdigest()

    async def read(self, session_id: str, lifetime: int) -> bytes:
        async with self.factory() as db:
            data = await db.scalar(
                select(SessionRow.data).where(
                    SessionRow.id == self.digest(session_id), SessionRow.expires > now()
                )
            )
            return data or b"{}"

    async def write(self, session_id: str, data: bytes, lifetime: int, ttl: int) -> str:
        async with self.factory.begin() as db:
            insert = sqlite_insert if db.bind and db.bind.dialect.name == "sqlite" else pg_insert
            stmt = insert(SessionRow).values(
                id=self.digest(session_id),
                data=data,
                expires=now() + timedelta(seconds=max(ttl, 0)),
            )
            await db.execute(
                stmt.on_conflict_do_update(
                    index_elements=[SessionRow.id],
                    set_={"data": data},
                    where=SessionRow.expires > now(),
                )
            )
        return session_id

    async def remove(self, session_id: str) -> None:
        async with self.factory.begin() as db:
            await db.execute(
                update(SessionRow)
                .where(SessionRow.id == self.digest(session_id))
                .values(data=b"{}", expires=now())
            )


class SQLRateLimiter:
    """Shared fixed windows, atomic increments across API workers."""

    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self.factory = factory

    async def allow(self, key: str, rule: str = "10/minute") -> bool:
        limit = parse(rule)
        window = limit.get_expiry()
        bucket = int(now().timestamp()) // window
        digest = hashlib.sha256(f"{key}:{bucket}".encode()).hexdigest()
        async with self.factory.begin() as db:
            insert = sqlite_insert if db.bind and db.bind.dialect.name == "sqlite" else pg_insert
            stmt = insert(RateRow).values(
                key=digest, count=1, expires=now() + timedelta(seconds=window)
            )
            count = await db.scalar(
                stmt.on_conflict_do_update(
                    index_elements=[RateRow.key], set_={"count": RateRow.count + 1}
                ).returning(RateRow.count)
            )
            return count is not None and count <= limit.amount
