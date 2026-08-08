"""
Modelos ORM de RefreshToken y LoginAttempt.

Ninguno de los dos está definido en la documentación más allá del nombre del
endpoint (`POST /api/v1/auth/refresh`) y la regla de rate limiting de
04_MODULE_01_SPEC.md §D.1 ("máximo 5 intentos fallidos por usuario en 15
minutos"). Diseño de este incremento:

- `refresh_tokens`: tokens opacos (no JWT) generados con `secrets.token_urlsafe`,
  almacenados solo como hash (nunca el valor plano — igual que una contraseña).
  Se revocan y rotan en cada uso (`POST /auth/refresh` emite un token nuevo y
  marca el usado como revocado), lo que permite invalidar sesiones específicas
  sin imponer sesión única (la autorización prohíbe explícitamente restringir
  a un solo dispositivo). Esto es lo que hace verificable un "refresh token
  inválido/expirado" como algo distinto de un access token expirado.
- `login_attempts`: un registro por intento de login (exitoso o no), usado
  para calcular el rate limiting por email en una ventana de 15 minutos.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from gastroerp.infrastructure.db.session import Base


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class LoginAttempt(Base):
    __tablename__ = "login_attempts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    exitoso: Mapped[bool] = mapped_column(Boolean, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
