"""
Caso de uso: refresh de access token, con rotación del refresh token.

Rotación: cada uso de un refresh token lo revoca y emite uno nuevo. Esto
permite detectar reuso de un token robado (si un token revocado se vuelve a
presentar, es indicio de compromiso) sin imponer sesión única — cada
dispositivo mantiene su propia cadena de refresh tokens.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.auth.models import RefreshToken
from gastroerp.domain.errors import AuthenticationError
from gastroerp.domain.users.models import User
from gastroerp.infrastructure.security.tokens import (
    AccessTokenClaims,
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
    refresh_token_expiry,
)

_INVALID_MESSAGE = "Refresh token inválido o expirado"


async def refresh_access_token(session: AsyncSession, raw_token: str) -> tuple[str, str]:
    """Devuelve (access_token, nuevo_refresh_token_raw)."""
    token_hash = hash_refresh_token(raw_token)
    stored = (
        await session.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    ).scalar_one_or_none()

    now = datetime.now(timezone.utc)
    if stored is None or stored.revoked_at is not None or stored.expires_at < now:
        raise AuthenticationError(_INVALID_MESSAGE)

    user = await session.get(User, stored.user_id)
    if user is None or not user.activo:
        raise AuthenticationError(_INVALID_MESSAGE)

    stored.revoked_at = now

    access_token = create_access_token(
        AccessTokenClaims(
            sub=user.id, email=user.email, company_id=user.company_id, role_id=user.role_id
        )
    )
    new_raw = generate_refresh_token()
    session.add(
        RefreshToken(
            id=uuid.uuid4(),
            user_id=user.id,
            token_hash=hash_refresh_token(new_raw),
            expires_at=refresh_token_expiry(),
        )
    )
    await session.commit()
    return access_token, new_raw
