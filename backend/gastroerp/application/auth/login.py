"""
Caso de uso: login.

Reglas (04_MODULE_01_SPEC.md §D.1):
- Mensaje genérico "Credenciales inválidas" para email inexistente o
  contraseña incorrecta (nunca revelar si el email existe).
- Mensaje distinto "Cuenta desactivada, contacte al administrador" cuando el
  email y la contraseña son correctos pero el usuario está inactivo.
- Máximo 5 intentos fallidos por email en una ventana de 15 minutos.
"""

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gastroerp.domain.auth.models import LoginAttempt, RefreshToken
from gastroerp.domain.errors import AuthenticationError, RateLimitedError
from gastroerp.domain.users.models import User
from gastroerp.infrastructure.security.password import hash_password, verify_password
from gastroerp.infrastructure.security.tokens import (
    AccessTokenClaims,
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
    refresh_token_expiry,
)

MAX_FAILED_ATTEMPTS = 5
RATE_LIMIT_WINDOW = timedelta(minutes=15)

# Hash fijo usado cuando el email no existe, para que verify_password() haga
# el mismo trabajo computacional que con un usuario real y no delate por
# tiempo de respuesta si el email está registrado o no.
_DUMMY_HASH = hash_password("timing-attack-mitigation-constant")


async def _count_recent_failed_attempts(session: AsyncSession, email: str) -> int:
    window_start = datetime.now(timezone.utc) - RATE_LIMIT_WINDOW
    stmt = select(func.count()).select_from(LoginAttempt).where(
        LoginAttempt.email == email,
        LoginAttempt.exitoso.is_(False),
        LoginAttempt.created_at >= window_start,
    )
    return (await session.execute(stmt)).scalar_one()


async def _record_attempt(session: AsyncSession, email: str, exitoso: bool) -> None:
    session.add(LoginAttempt(id=uuid.uuid4(), email=email, exitoso=exitoso))
    await session.commit()


async def login(
    session: AsyncSession, email: str, password: str
) -> tuple[str, str]:
    """Devuelve (access_token, refresh_token_raw)."""
    if await _count_recent_failed_attempts(session, email) >= MAX_FAILED_ATTEMPTS:
        raise RateLimitedError(
            "Demasiados intentos fallidos. Intente nuevamente en unos minutos."
        )

    user = (
        await session.execute(select(User).where(User.email == email).limit(1))
    ).scalar_one_or_none()

    if user is None:
        verify_password(password, _DUMMY_HASH)
        await _record_attempt(session, email, False)
        raise AuthenticationError("Credenciales inválidas")

    if not verify_password(password, user.password_hash):
        await _record_attempt(session, email, False)
        raise AuthenticationError("Credenciales inválidas")

    if not user.activo:
        await _record_attempt(session, email, False)
        raise AuthenticationError("Cuenta desactivada, contacte al administrador")

    await _record_attempt(session, email, True)

    access_token = create_access_token(
        AccessTokenClaims(
            sub=user.id, email=user.email, company_id=user.company_id, role_id=user.role_id
        )
    )
    raw_refresh = generate_refresh_token()
    session.add(
        RefreshToken(
            id=uuid.uuid4(),
            user_id=user.id,
            token_hash=hash_refresh_token(raw_refresh),
            expires_at=refresh_token_expiry(),
        )
    )
    await session.commit()
    return access_token, raw_refresh
