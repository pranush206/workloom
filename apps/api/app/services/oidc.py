"""Standards-based OIDC (Authorization Code + PKCE), per discovery document — works against any
compliant IdP (Okta, Azure AD, Auth0, Google Workspace, …). Not vendored to one provider's SDK.

Honesty note (see README "Implemented but requires configuration"): this flow is implemented to
spec and exercised by unit-level checks of its pieces, but has not been run end-to-end against a
live identity provider in this delivery, because none was available to configure. Treat it as
implemented-to-spec, not verified-against-a-real-IdP, the same caveat already applied to the
OpenAI/Gemini adapters.
"""

import base64
import hashlib
import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
from jose import jwt
from jose.exceptions import JWTError

from app.config import Settings

_discovery_cache: dict[str, tuple[dict, float]] = {}
_DISCOVERY_TTL_SECONDS = 3600


class OIDCError(Exception):
    pass


@dataclass
class OIDCClaims:
    subject: str
    email: str
    full_name: str


async def discover(issuer: str) -> dict:
    cached = _discovery_cache.get(issuer)
    if cached and cached[1] > time.time():
        return cached[0]

    url = issuer.rstrip("/") + "/.well-known/openid-configuration"
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.get(url)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise OIDCError(f"Could not reach the OIDC discovery document at {url}: {exc}") from exc
    document = response.json()
    _discovery_cache[issuer] = (document, time.time() + _DISCOVERY_TTL_SECONDS)
    return document


def generate_pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(40)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


async def build_authorization_url(settings: Settings, *, state: str, nonce: str, code_challenge: str) -> str:
    if not settings.oidc_configured:
        raise OIDCError("OIDC is not configured.")
    document = await discover(settings.oidc_issuer)
    params = {
        "response_type": "code",
        "client_id": settings.oidc_client_id,
        "redirect_uri": settings.oidc_redirect_uri,
        "scope": settings.oidc_scopes,
        "state": state,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    query = urlencode(params)
    return f"{document['authorization_endpoint']}?{query}"


async def exchange_code_for_claims(settings: Settings, *, code: str, code_verifier: str, nonce: str) -> OIDCClaims:
    document = await discover(settings.oidc_issuer)

    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            token_response = await client.post(
                document["token_endpoint"],
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": settings.oidc_redirect_uri,
                    "client_id": settings.oidc_client_id,
                    "client_secret": settings.oidc_client_secret,
                    "code_verifier": code_verifier,
                },
            )
            token_response.raise_for_status()
        except httpx.HTTPError as exc:
            raise OIDCError(f"Token exchange with the identity provider failed: {exc}") from exc

        tokens = token_response.json()
        id_token = tokens.get("id_token")
        if not id_token:
            raise OIDCError("The identity provider did not return an id_token.")

        try:
            jwks_response = await client.get(document["jwks_uri"])
            jwks_response.raise_for_status()
        except httpx.HTTPError as exc:
            raise OIDCError(f"Could not fetch the identity provider's signing keys: {exc}") from exc
        jwks = jwks_response.json()

    try:
        claims = jwt.decode(
            id_token,
            jwks,
            algorithms=["RS256"],
            audience=settings.oidc_client_id,
            issuer=settings.oidc_issuer,
            options={"verify_at_hash": False},
        )
    except JWTError as exc:
        raise OIDCError(f"The identity provider's id_token failed verification: {exc}") from exc

    if claims.get("nonce") != nonce:
        raise OIDCError("id_token nonce did not match — possible replay attempt; login rejected.")

    email = claims.get("email")
    if not email:
        raise OIDCError("The identity provider did not include an email claim.")

    return OIDCClaims(
        subject=claims["sub"],
        email=email.lower(),
        full_name=claims.get("name") or email.split("@")[0],
    )
