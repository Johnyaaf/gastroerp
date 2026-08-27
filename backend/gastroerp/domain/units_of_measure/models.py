"""
Modelo ORM de UnitOfMeasure — 10_MODULE_04_SPEC.md §D, 03_DATABASE.md §3.

Company-scoped (no location-scoped) — mismo criterio que `PaymentMethod`
(`domain/payment_methods/models.py`): "Catálogo (`kg, g, l, ml, un`, etc.)"
son valores de ejemplo, no un enum cerrado — `nombre` es texto libre, la
empresa crea sus propias unidades vía CRUD, sin seed automático (mismo
principio ya cerrado para `cash_registers`: una empresa nueva empieza en
cero, sin datos precargados).
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from gastroerp.infrastructure.db.session import Base


class UnitOfMeasure(Base):
    __tablename__ = "units_of_measure"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True
    )
    nombre: Mapped[str] = mapped_column(String(50), nullable=False)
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
