import secrets
import time
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr, Field, ValidationError
from sqlalchemy.exc import IntegrityError
from starsessions import get_session_id, load_session, regenerate_session_id

from app.domain.models import AuthError
from app.infrastructure.oidc import oidc_client
from app.presentation.api import Service, csrf, rate_limit

router = APIRouter(prefix="/api/auth/oidc", tags=["OpenID Connect"])


class IdentityClaims(BaseModel):
    sub: str = Field(min_length=1, max_length=255)
    email: EmailStr
    name: str = Field(default="SSO member", min_length=1, max_length=100)
    email_verified: bool = False


def enabled(request: Request) -> Any:
    settings = request.app.state.settings
    if not settings.oidc_enabled:
        raise HTTPException(404, "SSO is not configured")
    return settings


@router.post("/login", dependencies=[Depends(csrf)])
async def login(request: Request) -> dict[str, str]:
    settings = enabled(request)
    await rate_limit(request)
    try:
        client = await oidc_client(settings)
        request.session["oidc_started"] = time.time()
        request.session["oidc_nonce"] = secrets.token_urlsafe(32)
        response = await client.authorize_redirect(
            request,
            settings.public_url.rstrip("/") + "/api/auth/oidc/callback",
            nonce=request.session["oidc_nonce"],
        )
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise HTTPException(503, "SSO is temporarily unavailable. Please try again.") from exc
    return {"url": str(response.headers["location"])}


@router.get("/callback")
async def callback(request: Request, svc: Service) -> RedirectResponse:
    settings = enabled(request)
    from authlib.integrations.base_client.errors import OAuthError
    from joserfc.errors import JoseError

    await load_session(request)
    await rate_limit(request)
    try:
        started = request.session.pop("oidc_started", 0)
        expected_nonce = request.session.pop("oidc_nonce", "")
        if time.time() - started > 300 or not expected_nonce:
            raise ValueError("Expired login transaction")
        client = await oidc_client(settings)
        token = await client.authorize_access_token(
            request,
            leeway=30,
            claims_options={"iss": {"essential": True, "value": settings.oidc_issuer.rstrip("/")}},
        )
        claims = IdentityClaims.model_validate(token.get("userinfo", {}))
        if not secrets.compare_digest(str(token["userinfo"].get("nonce", "")), expected_nonce):
            raise ValueError("Invalid nonce")
        if token["userinfo"].get("email_verified") is not True:
            raise AuthError("Verify your email with your SSO provider first")
        user = await svc.authenticate_identity(
            settings.oidc_issuer.rstrip("/"), claims.sub, str(claims.email).casefold(), claims.name
        )
        await svc.uow.commit()
    except AuthError:
        await svc.uow.rollback()
        return RedirectResponse(settings.public_url + "/login?sso_error=account", status_code=303)
    except (
        OAuthError,
        JoseError,
        httpx.HTTPError,
        ValueError,
        KeyError,
        ValidationError,
        IntegrityError,
    ):
        await svc.uow.rollback()
        await svc.uow.audit("oidc.login_failed", None)
        await svc.uow.commit()
        return RedirectResponse(settings.public_url + "/login?sso_error=failed", status_code=303)
    old = get_session_id(request)
    if old:
        await request.app.state.store.remove(old)
    request.session.clear()
    regenerate_session_id(request)
    request.session.update(
        uid=user.id,
        version=user.session_version,
        csrf=secrets.token_urlsafe(32),
        auth_method="oidc",
    )
    # Provider tokens are deliberately discarded; browser receives only a local session cookie.
    return RedirectResponse(settings.public_url + settings.login_redirect, status_code=303)
