"""
Emisión y validación de access tokens (JWT) y refresh tokens (opacos).

Decisión CERRADA por el Product Owner (autorización Incremento 1): el JWT NO
lleva el array de permisos. Los claims son exactamente los necesarios para
identificar al usuario y su empresa/rol; los permisos y los locales
autorizados se resuelven server-side en cada request contra la base de datos
(ver application/auth y core/security_deps.py), así un cambio de permisos o de
locales asignados se refleja de inmediato sin esperar a que expire el token.

Los refresh tokens son opacos (no JWT), generados con secrets.token_urlsafe y
almacenados en `refresh_tokens` solo como hash SHA-256 (nunca el valor plano).
No es necesario un hash lento tipo bcrypt aquí porque el token ya tiene alta
entropía (256 bits) — a diferencia de una contraseña elegida por un humano.
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt

from gastroerp.core.config import get_settings

ACCESS_TOKEN_TYPE = "access"
REFRESH_TOKEN_BYTES = 32
REFRESH_TOKEN_EXPIRE_DAYS = 30


@dataclass(frozen=True)
class AccessTokenClaims:
    sub: uuid.UUID
    email: str
    company_id: uuid.UUID
    role_id: uuid.UUID


class InvalidTokenError(Exception):
    pass


def create_access_token(claims: AccessTokenClaims) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(claims.sub),
        "email": claims.email,
        "company_id": str(claims.company_id),
        "role_id": str(claims.role_id),
        "type": ACCESS_TOKEN_TYPE,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_access_token_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> AccessTokenClaims:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:
        raise InvalidTokenError(str(exc)) from exc

    if payload.get("type") != ACCESS_TOKEN_TYPE:
        raise InvalidTokenError("El token no es un access token")

    try:
        return AccessTokenClaims(
            sub=uuid.UUID(payload["sub"]),
            email=payload["email"],
            company_id=uuid.UUID(payload["company_id"]),
            role_id=uuid.UUID(payload["role_id"]),
        )
    except (KeyError, ValueError) as exc:
        raise InvalidTokenError("Claims del token incompletos o inválidos") from exc


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_refresh_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def refresh_token_expiry() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
