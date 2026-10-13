import secrets

import pytest
from conftest import csrf, register_login
from sqlalchemy import select

from app.application.services import AuthService
from app.domain.models import AuthError
from app.infrastructure.database import EmailRow, SQLUnitOfWork


def service(app, uow):
    state = app.state
    return AuthService(
        uow,
        state.hasher,
        state.dummy_hash,
        state.settings.roles,
        state.settings.public_url,
        state.settings.default_role,
    )


async def test_sso_disabled_by_default(client):
    assert (await client.get("/api/config")).json()["ssoEnabled"] is False
    assert (
        await client.post("/api/auth/oidc/login", headers=await csrf(client))
    ).status_code == 404


async def test_identity_mapping_and_no_password_fallback(client):
    app = client.authforge_app
    async with SQLUnitOfWork(app.state.factory) as uow:
        svc = service(app, uow)
        user = await svc.authenticate_identity(
            "https://issuer.example", "subject-1", "sso@example.com", "SSO"
        )
        assert user.verified and not user.password_enabled and user.role == "member"
        await uow.commit()
        same = await svc.authenticate_identity(
            "https://issuer.example", "subject-1", "changed@example.com", "SSO"
        )
        assert same.id == user.id
        await svc.request_token(user.email, "reset")
        await uow.commit()
        assert await uow.session.scalar(select(EmailRow)) is None
        with pytest.raises(AuthError):
            await svc.authenticate(user.email, secrets.token_urlsafe(16))


async def test_matching_email_does_not_link_local_account(client):
    await register_login(client)
    app = client.authforge_app
    async with SQLUnitOfWork(app.state.factory) as uow:
        with pytest.raises(AuthError, match="existing sign-in"):
            await service(app, uow).authenticate_identity(
                "https://issuer.example", "outsider", "alex@example.com", "Other"
            )
        assert await uow.identity_user("https://issuer.example", "outsider") is None


async def test_unsolicited_oidc_callback_is_rejected(client):
    pytest.importorskip("authlib")
    client.authforge_app.state.settings.oidc_enabled = True
    response = await client.get("/api/auth/oidc/callback?code=fake&state=fake")
    assert response.status_code == 303
    assert "sso_error=failed" in response.headers["location"]
    assert (await client.get("/api/auth/me")).status_code == 401


@pytest.mark.parametrize("failure", [None, "issuer", "audience", "nonce", "expired", "signature"])
async def test_real_id_token_validation(monkeypatch, failure):
    import json
    import time

    jwt = pytest.importorskip("jwt")
    pytest.importorskip("authlib")
    import httpx
    from cryptography.hazmat.primitives.asymmetric import rsa
    from joserfc.errors import JoseError

    from app.config.settings import Settings
    from app.infrastructure.oidc import oidc_client

    issuer = "https://identity.example/realms/test"

    class Discovery:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def get(self, url):
            return httpx.Response(
                200,
                request=httpx.Request("GET", url),
                json={
                    "issuer": issuer,
                    "authorization_endpoint": issuer + "/auth",
                    "token_endpoint": issuer + "/token",
                    "jwks_uri": issuer + "/certs",
                },
            )

    monkeypatch.setattr(httpx, "AsyncClient", Discovery)
    client = await oidc_client(Settings(oidc_issuer=issuer, oidc_client_secret="test-only"))
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    jwk.update(kid="test-key", use="sig", alg="RS256")
    client.server_metadata["jwks"] = {"keys": [jwk]}
    claims = {
        "iss": issuer,
        "sub": "subject",
        "aud": "authforge-web",
        "nonce": "expected-nonce",
        "iat": int(time.time()),
        "exp": int(time.time()) + 300,
    }
    if failure == "issuer":
        claims["iss"] = "https://attacker.example"
    if failure == "audience":
        claims["aud"] = "other-client"
    if failure == "nonce":
        claims["nonce"] = "wrong-nonce"
    if failure == "expired":
        claims["exp"] = int(time.time()) - 300
    signing_key = (
        rsa.generate_private_key(public_exponent=65537, key_size=2048)
        if failure == "signature"
        else key
    )
    token = {
        "id_token": jwt.encode(claims, signing_key, algorithm="RS256", headers={"kid": "test-key"})
    }
    if failure:
        with pytest.raises(JoseError):
            await client.parse_id_token(token, nonce="expected-nonce", leeway=30)
    else:
        result = await client.parse_id_token(token, nonce="expected-nonce", leeway=30)
        assert result["sub"] == "subject"
