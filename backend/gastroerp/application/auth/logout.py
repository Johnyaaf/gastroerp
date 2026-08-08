"""
Caso de uso: logout (revoca un único refresh token, no todas las sesiones del
usuario — coherente con la regla de múltiples dispositivos sin sesión única).

No es parte del API conceptual de 04_MODULE_01_SPEC.md §G, pero es necesario
para que un refresh token pueda revocarse explícitamente (de lo contrario
seguiría siendo válido hasta expirar en 30 días). Se documenta como adición
de este incremento en la entrega final.
"""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.auth.models import RefreshToken
from gastroerp.infrastructure.security.tokens import hash_refresh_token


async def logout(session: AsyncSession, raw_token: str) -> None:
    token_hash = hash_refresh_token(raw_token)
    stored = (
        await session.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    ).scalar_one_or_none()

    if stored is not None and stored.revoked_at is None:
        stored.revoked_at = datetime.now(timezone.utc)
        await session.commit()
