from typing import Literal, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    environment: Literal["development", "production", "test"] = "development"
    database_url: str = "postgresql+psycopg://localhost/authforge"
    public_url: str = "http://localhost:5173"
    allowed_origins: list[str] = ["http://localhost:5173"]
    allowed_hosts: list[str] = ["localhost", "127.0.0.1", "testserver", "backend"]
    cookie_secure: bool = False
    session_seconds: int = Field(default=28800, ge=60, le=604800)
    brand_name: str = "AuthForge"
    login_redirect: str = "/dashboard"
    default_role: str = "member"
    roles: dict[str, list[str]] = {
        "member": ["profile:read"],
        "admin": ["profile:read", "users:read", "users:manage"],
    }
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_start_tls: bool = False
    email_from: str = "authforge@localhost"
    oidc_enabled: bool = False
    oidc_issuer: str = "http://localhost:8080/realms/authforge"
    oidc_backchannel: str = ""
    oidc_client_id: str = "authforge-web"
    oidc_client_secret: str = ""

    @model_validator(mode="after")
    def validate_security(self) -> Self:
        if self.smtp_host == "smtp.gmail.com" and not self.smtp_username:
            raise ValueError("Gmail SMTP requires a username and App Password")
        if bool(self.smtp_username) != bool(self.smtp_password):
            raise ValueError("SMTP username and password must be configured together")
        if self.smtp_username and not self.smtp_start_tls:
            raise ValueError("Authenticated SMTP requires STARTTLS")
        if self.oidc_enabled and not self.oidc_client_secret:
            raise ValueError("OIDC requires a confidential client secret")
        if self.environment == "production" and self.oidc_enabled:
            if not self.oidc_issuer.startswith("https://") or self.oidc_backchannel:
                raise ValueError("Production OIDC requires HTTPS without a development backchannel")
        if self.default_role not in self.roles:
            raise ValueError("default_role must exist")
        if not self.login_redirect.startswith("/") or self.login_redirect.startswith("//"):
            raise ValueError("login_redirect must be a local path")
        if "*" in self.allowed_origins or "*" in self.allowed_hosts:
            raise ValueError("Explicit origin and host allowlists required")
        if self.environment == "production":
            if not self.cookie_secure or not self.public_url.startswith("https://"):
                raise ValueError("Production requires HTTPS and Secure cookies")
            if not self.smtp_start_tls or not all(
                o.startswith("https://") for o in self.allowed_origins
            ):
                raise ValueError("Production requires SMTP TLS and HTTPS origins")
        return self
