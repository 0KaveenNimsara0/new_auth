import hashlib
import secrets
from uuid import uuid4

from app.application.ports import PasswordHasher, UnitOfWork
from app.domain.models import AuthError, User, permits


class AuthService:
    """Application facade. Caller owns one transaction per operation."""

    def __init__(
        self,
        uow: UnitOfWork,
        hasher: PasswordHasher,
        dummy_hash: str,
        roles: dict[str, list[str]],
        public_url: str,
        default_role: str,
    ) -> None:
        self.uow, self.hasher, self.dummy_hash = uow, hasher, dummy_hash
        self.roles, self.public_url, self.default_role = roles, public_url, default_role

    async def register(self, email: str, password: str, name: str) -> None:
        encoded = await self.hasher.hash(password)
        if await self.uow.users.by_email(email):
            return
        user = User(str(uuid4()), email, encoded, name, role=self.default_role)
        await self.uow.users.save(user)
        await self.send_token(user, "verify")
        await self.uow.audit("user.registered", user.id)

    async def authenticate(self, email: str, password: str) -> User:
        user = await self.uow.users.by_email(email)
        valid = await self.hasher.verify(
            password, user.password_hash if user and user.password_enabled else self.dummy_hash
        )
        if not user or not valid or not user.active or not user.password_enabled:
            await self.uow.audit("login.failed", None)
            # Preserve failed-attempt audit even though the request is rejected.
            await self.uow.commit()
            raise AuthError("Invalid email or password")
        await self.uow.audit("login.succeeded", user.id)
        return user

    async def current(self, user_id: str, version: int) -> User:
        user = await self.uow.users.by_id(user_id)
        if not user or not user.active or user.session_version != version:
            raise AuthError("Authentication required")
        return user

    async def send_token(self, user: User, purpose: str) -> None:
        token = secrets.token_urlsafe(32)
        await self.uow.issue_token(user.id, purpose, hashlib.sha256(token.encode()).hexdigest())
        # Fragment prevents tokens from appearing in HTTP access logs and referrers.
        await self.uow.queue_email(
            user.email, f"AuthForge: {purpose}", f"{self.public_url}/{purpose}#token={token}"
        )

    async def request_token(self, email: str, purpose: str) -> None:
        user = await self.uow.users.by_email(email)
        if user and not user.password_enabled:
            return
        if user and user.active and (purpose != "verify" or not user.verified):
            await self.send_token(user, purpose)

    async def redeem(self, token: str, purpose: str, password: str | None = None) -> None:
        uid = await self.uow.consume_token(purpose, hashlib.sha256(token.encode()).hexdigest())
        user = await self.uow.users.by_id(uid, lock=True) if uid else None
        if not user or not user.active or not user.password_enabled:
            raise AuthError("Invalid or expired link")
        if purpose == "reset" and password:
            user.password_hash = await self.hasher.hash(password)
            user.session_version += 1
        elif purpose == "verify":
            user.verified = True
        else:
            raise AuthError("Invalid request")
        await self.uow.users.save(user)
        await self.uow.audit(f"user.{purpose}", user.id)

    async def change_password(self, user: User, old: str, new: str) -> None:
        locked = await self.uow.users.by_id(user.id, lock=True)
        if (
            not locked
            or not locked.password_enabled
            or not await self.hasher.verify(old, locked.password_hash)
        ):
            raise AuthError("Invalid current password")
        locked.password_hash = await self.hasher.hash(new)
        locked.session_version += 1
        await self.uow.users.save(locked)
        await self.uow.audit("password.changed", user.id)

    async def assign_role(self, actor: User, target_id: str, role: str) -> None:
        if not permits(actor, "users:manage", self.roles) or role not in self.roles:
            raise AuthError("Permission denied")
        user = await self.uow.users.by_id(target_id, lock=True)
        if not user:
            raise AuthError("User unavailable")
        user.role = role
        user.session_version += 1
        await self.uow.users.save(user)
        await self.uow.audit("role.changed", actor.id)

    async def authenticate_identity(self, issuer: str, subject: str, email: str, name: str) -> User:
        uid = await self.uow.identity_user(issuer, subject)
        if uid:
            user = await self.uow.users.by_id(uid)
            if not user or not user.active:
                raise AuthError("SSO account unavailable")
        else:
            # Email is not an identity key. Never silently link to an existing account.
            if await self.uow.users.by_email(email):
                raise AuthError(
                    "Use your existing sign-in method. Account linking requires administrator assistance."
                )
            user = User(
                str(uuid4()),
                email,
                await self.hasher.hash(secrets.token_urlsafe(48)),
                name,
                role=self.default_role,
                verified=True,
                password_enabled=False,
            )
            await self.uow.users.save(user)
            await self.uow.link_identity(issuer, subject, user.id)
        await self.uow.audit("oidc.login", user.id)
        return user
