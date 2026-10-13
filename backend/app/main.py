import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starsessions import SessionMiddleware

from app.config.settings import Settings
from app.domain.models import AuthError
from app.infrastructure.security import ArgonHasher, SQLRateLimiter, SQLSessionStore
from app.presentation.api import router
from app.presentation.oidc import router as oidc_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine = create_async_engine(settings.database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    hasher = ArgonHasher()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.dummy_hash = await hasher.hash(secrets.token_urlsafe(32))
        yield
        await engine.dispose()

    app = FastAPI(title="AuthForge", version="0.1.0", lifespan=lifespan)
    app.state.settings, app.state.engine, app.state.factory = settings, engine, factory
    app.state.hasher = hasher
    app.state.store = SQLSessionStore(factory)
    app.state.limiter = SQLRateLimiter(factory)
    app.add_middleware(
        SessionMiddleware,
        store=app.state.store,
        cookie_name="__Host-authforge" if settings.cookie_secure else "authforge",
        cookie_https_only=settings.cookie_secure,
        cookie_same_site="lax",
        cookie_path="/",
        lifetime=settings.session_seconds,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    @app.exception_handler(AuthError)
    async def auth_error(request: Request, exc: AuthError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=401)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "X-Frame-Options": "DENY",
            }
        )
        if settings.cookie_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    app.include_router(router)
    app.include_router(oidc_router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
