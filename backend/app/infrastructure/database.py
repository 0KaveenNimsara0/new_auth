from datetime import UTC, datetime, timedelta
from types import TracebackType
from typing import Self, cast
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Integer, LargeBinary, String, Text, delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.domain.models import User


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class UserRow(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(512))
    name: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(64))
    verified: Mapped[bool] = mapped_column(Boolean)
    active: Mapped[bool] = mapped_column(Boolean)
    session_version: Mapped[int] = mapped_column(Integer)
    password_enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class IdentityRow(Base):
    __tablename__ = "external_identities"
    issuer: Mapped[str] = mapped_column(String(512), primary_key=True)
    subject: Mapped[str] = mapped_column(String(255), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)


class SessionRow(Base):
    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class TokenRow(Base):
    __tablename__ = "tokens"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    purpose: Mapped[str] = mapped_column(String(16))
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AuditRow(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    action: Mapped[str] = mapped_column(String(64))
    actor: Mapped[str | None] = mapped_column(String(36))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class EmailRow(Base):
    __tablename__ = "email_outbox"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    recipient: Mapped[str] = mapped_column(String(320))
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RateRow(Base):
    __tablename__ = "rate_limits"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    count: Mapped[int] = mapped_column(Integer)
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def entity(row: UserRow) -> User:
    return User(**{key: getattr(row, key) for key in User.__dataclass_fields__})


class SQLUsers:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def by_email(self, email: str) -> User | None:
        row = await self.session.scalar(select(UserRow).where(UserRow.email == email))
        return entity(row) if row else None

    async def by_id(self, user_id: str, *, lock: bool = False) -> User | None:
        query = select(UserRow).where(UserRow.id == user_id)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        row = await self.session.scalar(query)
        return entity(row) if row else None

    async def save(self, user: User) -> None:
        await self.session.merge(UserRow(**vars(user)))
        await self.session.flush()

    async def list_users(self, offset: int, limit: int) -> list[User]:
        rows = await self.session.scalars(
            select(UserRow).order_by(UserRow.id).offset(offset).limit(limit)
        )
        return [entity(row) for row in rows]


class SQLUnitOfWork:
    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self.session = factory()
        self.users = SQLUsers(self.session)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.session.rollback()
        await self.session.close()

    async def commit(self) -> None:
        await self.session.commit()

    async def identity_user(self, issuer: str, subject: str) -> str | None:
        return cast(
            str | None,
            await self.session.scalar(
                select(IdentityRow.user_id).where(
                    IdentityRow.issuer == issuer, IdentityRow.subject == subject
                )
            ),
        )

    async def link_identity(self, issuer: str, subject: str, user_id: str) -> None:
        self.session.add(IdentityRow(issuer=issuer, subject=subject, user_id=user_id))
        await self.session.flush()

    async def rollback(self) -> None:
        await self.session.rollback()

    async def audit(self, action: str, actor: str | None) -> None:
        self.session.add(AuditRow(id=str(uuid4()), action=action, actor=actor))

    async def issue_token(self, user_id: str, purpose: str, digest: str) -> None:
        await self.session.execute(
            delete(TokenRow).where(TokenRow.user_id == user_id, TokenRow.purpose == purpose)
        )
        self.session.add(
            TokenRow(
                digest=digest,
                user_id=user_id,
                purpose=purpose,
                expires=now() + timedelta(minutes=30),
            )
        )

    async def consume_token(self, purpose: str, digest: str) -> str | None:
        result = await self.session.execute(
            delete(TokenRow)
            .where(TokenRow.digest == digest, TokenRow.purpose == purpose, TokenRow.expires > now())
            .returning(TokenRow.user_id)
        )
        return result.scalar_one_or_none()

    async def queue_email(self, recipient: str, subject: str, body: str) -> None:
        self.session.add(EmailRow(id=str(uuid4()), recipient=recipient, subject=subject, body=body))
