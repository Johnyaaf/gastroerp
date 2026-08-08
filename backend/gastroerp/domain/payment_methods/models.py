"""
Modelos ORM de PaymentMethod y PosTerminal — 04_MODULE_01_SPEC.md §D.12,
03_DATABASE.md §6.

Decisión inferida (documentada en la entrega, no bloqueante): 03_DATABASE.md
describe `payment_methods` como catálogo sin `location_id` (a diferencia de
`pos_terminals`, que sí tiene `location_id` explícito en la spec). D.12 habla
de "qué medios de pago acepta el local", pero no existe ninguna tabla de
enlace local↔medio_de_pago documentada. Se modela `payment_methods` como
company-scoped (no local-scoped) siguiendo literalmente 03_DATABASE.md, y la
regla "al menos un medio de pago activo" se aplica a nivel de empresa. Esto
no tiene efecto práctico distinto en el MVP (una sola empresa, un solo local).
Si más adelante se requiere habilitar medios de pago por local de forma
independiente, hace falta una tabla de enlace nueva — no construida aquí para
no inventar modelo de datos no autorizado.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from gastroerp.infrastructure.db.session import Base


class PaymentMethod(Base):
    __tablename__ = "payment_methods"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True
    )
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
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


class PosTerminal(Base):
    __tablename__ = "pos_terminals"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    location_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("locations.id"), nullable=False, index=True
    )
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    proveedor: Mapped[str | None] = mapped_column(String(100), nullable=True)
    codigo_comercio: Mapped[str | None] = mapped_column(String(50), nullable=True)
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
