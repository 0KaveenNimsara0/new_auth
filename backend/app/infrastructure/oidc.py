"""Discovery adapter. Authlib owns authorization, PKCE, state and ID-token validation."""

from typing import Any
from urllib.parse import urlsplit

import httpx

from app.config.settings import Settings


async def oidc_client(settings: Settings) -> Any:
    # Optional dependency: local password-only deployments need not install OIDC extras.
    from authlib.integrations.starlette_client import OAuth

    issuer = settings.oidc_issuer.rstrip("/")
    parsed = urlsplit(issuer)
    public_origin = f"{parsed.scheme}://{parsed.netloc}"

    def backchannel(url: str) -> str:
        if not url.startswith(issuer + "/"):
            raise ValueError("OIDC endpoints must belong to the configured issuer")
        if settings.oidc_backchannel:
            return settings.oidc_backchannel.rstrip("/") + url[len(public_origin) :]
        return url

    async with httpx.AsyncClient(timeout=10, follow_redirects=False) as http:
        response = await http.get(backchannel(issuer + "/.well-known/openid-configuration"))
        response.raise_for_status()
        metadata = response.json()
    if metadata.get("issuer") != issuer:
        raise ValueError("Unexpected OIDC discovery issuer")
    authorization = str(metadata["authorization_endpoint"])
    backchannel(authorization)  # Validate, but keep the browser-facing URL.
    oauth = OAuth()
    client = oauth.register(
        "keycloak",
        client_id=settings.oidc_client_id,
        client_secret=settings.oidc_client_secret,
        authorize_url=authorization,
        access_token_url=backchannel(str(metadata["token_endpoint"])),
        jwks_uri=backchannel(str(metadata["jwks_uri"])),
        issuer=issuer,
        id_token_signing_alg_values_supported=["RS256"],
        client_kwargs={
            "scope": "openid profile email",
            "code_challenge_method": "S256",
            "token_endpoint_auth_method": "client_secret_basic",
            "timeout": 10,
        },
    )
    client.framework.expires_in = 300
    return client
