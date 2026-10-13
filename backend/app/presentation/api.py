import secrets
from collections.abc import AsyncIterator, Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy.exc import IntegrityError
from starsessions import get_session_id, load_session, regenerate_session_id

from app.application.services import AuthService
from app.domain.models import User, permits
from app.infrastructure.database import SQLUnitOfWork

router = APIRouter(prefix="/api")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


class EmailInput(Input):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def canonical_email(cls, value: str) -> str:
        return value.casefold()


class Credentials(EmailInput):
    password: str = Field(min_length=1, max_length=128)


class Registration(Credentials):
    password: str = Field(min_length=12, max_length=128)
    name: str = Field(min_length=1, max_length=100)


class Profile(Input):
    name: str = Field(min_length=1, max_length=100)


class ChangePassword(Input):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class Token(Input):
    token: str = Field(min_length=20, max_length=100)


class Reset(Token):
    password: str = Field(min_length=12, max_length=128)


class Role(Input):
    role: str = Field(min_length=1, max_length=64)


class UserOutput(BaseModel):
    id: str
    email: str
    name: str
    role: str
    verified: bool
    active: bool
    password_enabled: bool
    permissions: list[str]


def output(request: Request, user: User) -> UserOutput:
    return UserOutput(
        **{
            k: getattr(user, k)
            for k in ("id", "email", "name", "role", "verified", "active", "password_enabled")
        },
        permissions=request.app.state.settings.roles.get(user.role, []),
    )


async def service(request: Request) -> AsyncIterator[AuthService]:
    state = request.app.state
    async with SQLUnitOfWork(state.factory) as uow:
        yield AuthService(
            uow,
            state.hasher,
            state.dummy_hash,
            state.settings.roles,
            state.settings.public_url,
            state.settings.default_role,
        )
        await uow.commit()


Service = Annotated[AuthService, Depends(service, scope="function")]


async def csrf(request: Request) -> None:
    await load_session(request)
    origin = request.headers.get("origin")
    expected = request.session.get("csrf", "")
    supplied = request.headers.get("x-csrf-token", "")
    if (
        origin not in request.app.state.settings.allowed_origins
        or not expected
        or not secrets.compare_digest(expected, supplied)
    ):
        raise HTTPException(403, "Invalid request origin or CSRF token")


async def current_user(request: Request, svc: Service) -> User:
    await load_session(request)
    return await svc.current(request.session.get("uid", ""), request.session.get("version", -1))


Current = Annotated[User, Depends(current_user)]


def require_permission(permission: str, *, verified: bool = False) -> Callable[..., Any]:
    async def dependency(request: Request, user: Current) -> User:
        if not permits(user, permission, request.app.state.settings.roles):
            raise HTTPException(403, "Permission denied")
        if verified and not user.verified:
            raise HTTPException(403, "Verify your email before accessing member management.")
        return user

    return dependency


async def rate_limit(request: Request, account: str = "") -> None:
    ip = request.client.host if request.client else "unknown"
    limiter = request.app.state.limiter
    if not await limiter.allow(f"ip:{ip}", "60/minute"):
        raise HTTPException(429, "Too many requests", headers={"Retry-After": "60"})
    if account and not await limiter.allow(f"account:{account}", "10/minute"):
        raise HTTPException(429, "Too many requests", headers={"Retry-After": "60"})


@router.get("/config")
async def config(request: Request) -> dict[str, str | bool]:
    s = request.app.state.settings
    return {
        "brand": s.brand_name,
        "loginRedirect": s.login_redirect,
        "ssoEnabled": s.oidc_enabled,
        "ssoAccountUrl": s.oidc_issuer.rstrip("/") + "/account" if s.oidc_enabled else "",
    }


@router.get("/auth/csrf")
async def csrf_token(request: Request) -> dict[str, str]:
    await rate_limit(request)
    await load_session(request)
    if "csrf" not in request.session:
        regenerate_session_id(request)
        request.session["csrf"] = secrets.token_urlsafe(32)
    return {"token": request.session["csrf"]}


@router.post("/auth/register", status_code=202, dependencies=[Depends(csrf)])
async def register(data: Registration, request: Request, svc: Service) -> dict[str, str]:
    await rate_limit(request, data.email)
    try:
        await svc.register(data.email, data.password, data.name)
        await svc.uow.commit()
    except IntegrityError:
        # Concurrent duplicate signup receives the same generic response.
        await svc.uow.rollback()
    return {"message": "If eligible, your account is ready. Check your email to verify it."}


@router.post("/auth/login", dependencies=[Depends(csrf)])
async def login(data: Credentials, request: Request, svc: Service) -> UserOutput:
    await rate_limit(request, data.email)
    user = await svc.authenticate(data.email, data.password)
    old = get_session_id(request)
    if old:
        await request.app.state.store.remove(old)
    request.session.clear()
    regenerate_session_id(request)
    request.session.update(
        uid=user.id, version=user.session_version, csrf=secrets.token_urlsafe(32)
    )
    return output(request, user)


@router.post("/auth/logout", dependencies=[Depends(csrf)])
async def logout(request: Request, svc: Service) -> dict[str, str]:
    await svc.uow.audit("logout", request.session.get("uid"))
    request.session.clear()
    return {"message": "Signed out"}


@router.get("/auth/me")
async def me(request: Request, user: Current) -> UserOutput:
    return output(request, user)


@router.patch("/auth/profile", dependencies=[Depends(csrf)])
async def profile(data: Profile, request: Request, user: Current, svc: Service) -> UserOutput:
    locked = await svc.uow.users.by_id(user.id, lock=True)
    if not locked:
        raise HTTPException(401)
    locked.name = data.name
    await svc.uow.users.save(locked)
    await svc.uow.audit("profile.updated", user.id)
    return output(request, locked)


@router.post("/auth/change-password", dependencies=[Depends(csrf)])
async def change_password(
    data: ChangePassword, request: Request, user: Current, svc: Service
) -> dict[str, str]:
    await rate_limit(request, user.email)
    await svc.change_password(user, data.current_password, data.new_password)
    request.session.clear()
    return {"message": "Password changed. Sign in again."}


@router.post("/auth/request-reset", status_code=202, dependencies=[Depends(csrf)])
async def request_reset(data: EmailInput, request: Request, svc: Service) -> dict[str, str]:
    await rate_limit(request, data.email)
    await svc.request_token(data.email, "reset")
    return {"message": "If the account is eligible, an email is on its way."}


@router.post("/auth/request-verification", status_code=202, dependencies=[Depends(csrf)])
async def request_verification(data: EmailInput, request: Request, svc: Service) -> dict[str, str]:
    await rate_limit(request, data.email)
    await svc.request_token(data.email, "verify")
    return {"message": "If the account is eligible, an email is on its way."}


@router.post("/auth/reset", dependencies=[Depends(csrf)])
async def reset(data: Reset, request: Request, svc: Service) -> dict[str, str]:
    await rate_limit(request)
    await svc.redeem(data.token, "reset", data.password)
    return {"message": "Password reset. Sign in again."}


@router.post("/auth/verify", dependencies=[Depends(csrf)])
async def verify(data: Token, request: Request, svc: Service) -> dict[str, str]:
    await rate_limit(request)
    await svc.redeem(data.token, "verify")
    return {"message": "Email verified."}


@router.get("/protected", dependencies=[Depends(require_permission("profile:read"))])
async def protected() -> dict[str, str]:
    return {"message": "You reached a protected API using your server-managed session."}


@router.get("/admin/users", dependencies=[Depends(require_permission("users:read", verified=True))])
async def users(
    request: Request,
    svc: Service,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
) -> list[UserOutput]:
    return [output(request, u) for u in await svc.uow.users.list_users(offset, limit)]


@router.get("/admin/roles", dependencies=[Depends(require_permission("users:read", verified=True))])
async def roles(request: Request) -> list[str]:
    return list(request.app.state.settings.roles)


@router.put(
    "/admin/users/{user_id}/role",
    dependencies=[Depends(csrf), Depends(require_permission("users:manage", verified=True))],
)
async def role(user_id: str, data: Role, user: Current, svc: Service) -> dict[str, str]:
    await svc.assign_role(user, user_id, data.role)
    return {"message": "Role updated; existing sessions revoked."}
