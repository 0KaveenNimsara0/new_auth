from dataclasses import dataclass
from typing import Protocol


class AuthError(Exception):
    """Expected authentication or authorization failure."""


@dataclass
class User:
    id: str
    email: str
    password_hash: str
    name: str
    role: str = "member"
    verified: bool = False
    active: bool = True
    session_version: int = 0
    password_enabled: bool = True


class UserRepository(Protocol):
    async def by_email(self, email: str) -> User | None: ...
    async def by_id(self, user_id: str, *, lock: bool = False) -> User | None: ...
    async def save(self, user: User) -> None: ...
    async def list_users(self, offset: int, limit: int) -> list[User]: ...


def permits(user: User, permission: str, roles: dict[str, list[str]]) -> bool:
    return user.active and permission in roles.get(user.role, [])
