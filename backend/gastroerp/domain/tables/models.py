"""
Modelo ORM de Table (mesa) — 04_MODULE_01_SPEC.md §D.10, 03_DATABASE.md §4.

Este módulo solo define la EXISTENCIA de la mesa. El campo `estado`
(libre/ocupada/reservada/en_pago) es operativo y lo controla el módulo POS,
que todavía no existe — aquí siempre nace en `libre` y no hay endpoint para
cambiarlo (ver nota D.10 de la spec).
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from gastroerp.infrastructure.db.session import Base


class Table(Base):
    __tablename__ = "tables"
    __table_args__ = (UniqueConstraint("location_id", "numero", name="uq_tables_location_numero"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    location_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("locations.id"), nullable=False, index=True
    )
    numero: Mapped[int] = mapped_column(Integer, nullable=False)
    nombre: Mapped[str | None] = mapped_column(String(100), nullable=True)
    zona: Mapped[str | None] = mapped_column(String(100), nullable=True)
    capacidad: Mapped[int] = mapped_column(Integer, nullable=False)
    posicion_x: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    posicion_y: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="libre")
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
