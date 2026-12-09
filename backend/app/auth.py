"""Authentication and authorization.

Every request (except /health) must carry an access token from Keycloak:
``Authorization: Bearer <token>``. The token is a signed JWT; we check

- the signature against Keycloak's public keys (JWKS, fetched and cached),
- the issuer (our realm), the audience (``medai-api``: tokens issued for this
  API only), expiry and token type.

The user's clinical role (``arzt`` or ``pflege``) comes from the token's realm
roles and decides what they may document (see WRITE_ROLES). The frontend hides
actions a role may not use, but this module is the actual guard.
"""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass
from typing import Annotated, Literal

import httpx
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

Role = Literal["arzt", "pflege"]
CLINICAL_ROLES: tuple[Role, ...] = ("arzt", "pflege")
ROLE_LABELS: dict[str, str] = {"arzt": "Arzt", "pflege": "Pflege"}

# What each area of the record may be documented by. Reading is open to both.
# Status changes (resolve, stop, entered in error) follow the same rules.
Area = Literal[
    "patients", "encounters", "vitals", "allergies", "notes",
    "labs", "conditions", "medications", "careplans", "explanations", "ecg-analyses",
]  # fmt: skip
BOTH: frozenset[Role] = frozenset({"arzt", "pflege"})
DOCTOR: frozenset[Role] = frozenset({"arzt"})
WRITE_ROLES: dict[Area, frozenset[Role]] = {
    "patients": BOTH,
    "encounters": BOTH,
    "vitals": BOTH,
    "allergies": BOTH,
    "notes": BOTH,
    "labs": DOCTOR,
    "conditions": DOCTOR,
    "medications": DOCTOR,
    "careplans": DOCTOR,
    # AI explanations of reports for patients (P1): created and released by doctors
    "explanations": DOCTOR,
    # AI ECG analyses (K1): requested, released and discarded by doctors
    "ecg-analyses": DOCTOR,
}
AREA_LABELS: dict[Area, str] = {
    "patients": "Stammdaten",
    "encounters": "Besuche",
    "vitals": "Vitalwerte",
    "allergies": "Allergien",
    "notes": "Notizen",
    "labs": "Laborwerte",
    "conditions": "Diagnosen",
    "medications": "Verordnungen",
    "careplans": "Behandlungspläne",
    "explanations": "Patientenerklärungen",
    "ecg-analyses": "EKG-Analysen",
}

ALGORITHMS = ["RS256"]
LEEWAY_S = 30  # tolerated clock difference between Keycloak and us
JWKS_MIN_REFRESH_S = 30  # at most one key refresh per 30 s (unknown key ids)


@dataclass(frozen=True)
class User:
    username: str
    name: str
    given_name: str | None
    family_name: str | None
    roles: frozenset[Role]

    @property
    def practitioner_id(self) -> str:
        """FHIR id of the Practitioner that represents this user."""
        safe = re.sub(r"[^A-Za-z0-9\-.]", "-", self.username)
        return f"medai-user-{safe}"[:64]

    @property
    def role_label(self) -> str:
        return ", ".join(ROLE_LABELS[r] for r in CLINICAL_ROLES if r in self.roles)

    def may_write(self, area: Area) -> bool:
        return bool(self.roles & WRITE_ROLES[area])


class AuthUnavailableError(Exception):
    """Keycloak's key endpoint could not be reached."""


class TokenVerifier:
    """Verifies access tokens; caches the realm's signing keys by key id."""

    def __init__(self, issuer: str, audience: str, jwks_url: str, http: httpx.AsyncClient):
        self.issuer = issuer
        self.audience = audience
        self.jwks_url = jwks_url
        self._http = http
        self._keys: dict[str, jwt.PyJWK] = {}
        self._fetched_at = 0.0
        self._lock = asyncio.Lock()

    async def _refresh(self) -> None:
        try:
            response = await self._http.get(self.jwks_url)
            response.raise_for_status()
            jwks = response.json()
        except (httpx.HTTPError, ValueError) as err:
            raise AuthUnavailableError(str(err)) from err
        keys = {}
        for data in jwks.get("keys", []):
            if data.get("use", "sig") != "sig" or "kid" not in data:
                continue
            try:
                keys[data["kid"]] = jwt.PyJWK(data)
            except jwt.PyJWTError:
                continue  # key type we do not use (e.g. encryption keys)
        self._keys = keys
        self._fetched_at = time.monotonic()

    async def _key(self, kid: str) -> jwt.PyJWK | None:
        if kid not in self._keys:
            async with self._lock:
                # Keys rotate rarely; refresh for an unknown kid, but rate-limited
                # so a flood of forged tokens cannot hammer Keycloak.
                stale = time.monotonic() - self._fetched_at > JWKS_MIN_REFRESH_S
                if kid not in self._keys and (stale or not self._keys):
                    await self._refresh()
        return self._keys.get(kid)

    async def verify(self, token: str) -> User:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as err:
            raise _unauthorized("Ungültiges Token") from err
        key = await self._key(str(header.get("kid", "")))
        if key is None:
            raise _unauthorized("Unbekannter Signaturschlüssel")
        try:
            claims = jwt.decode(
                token,
                key,
                algorithms=ALGORITHMS,
                audience=self.audience,
                issuer=self.issuer,
                leeway=LEEWAY_S,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.ExpiredSignatureError as err:
            raise _unauthorized("Token abgelaufen") from err
        except jwt.PyJWTError as err:
            raise _unauthorized("Ungültiges Token") from err
        # Keycloak marks access tokens with typ "Bearer"; ID and refresh tokens differ.
        if claims.get("typ", "Bearer") != "Bearer":
            raise _unauthorized("Kein Zugriffstoken")
        return user_from_claims(claims)


def user_from_claims(claims: dict) -> User:
    realm_roles = (claims.get("realm_access") or {}).get("roles") or []
    roles = frozenset(r for r in CLINICAL_ROLES if r in realm_roles)
    username = str(claims.get("preferred_username") or claims["sub"])
    return User(
        username=username,
        name=str(claims.get("name") or username),
        given_name=claims.get("given_name"),
        family_name=claims.get("family_name"),
        roles=roles,
    )


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"}
    )


_bearer = HTTPBearer(auto_error=False)


async def current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    """Logged-in user with a clinical role; 401 without a valid token, 403 without a role."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("Anmeldung erforderlich")
    verifier: TokenVerifier = request.app.state.verifier
    try:
        user = await verifier.verify(credentials.credentials)
    except AuthUnavailableError as err:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Anmeldedienst nicht erreichbar"
        ) from err
    if not user.roles:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Keine klinische Rolle zugewiesen")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def check_write(user: User, area: Area) -> None:
    if not user.may_write(area):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Ihre Rolle ({user.role_label}) darf keine {AREA_LABELS[area]} dokumentieren.",
        )


def may_write(area: Area):
    """Dependency: the current user, if their role may document in ``area``."""

    async def dependency(user: CurrentUser) -> User:
        check_write(user, area)
        return user

    return dependency
