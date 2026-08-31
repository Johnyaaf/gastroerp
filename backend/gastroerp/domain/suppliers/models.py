"""
Modelo ORM de Supplier (proveedor) — 12_MODULE_05_SPEC.md v1.0 §D,
Incremento 1.

Company-scoped, mismo patrón que `Ingredient` (definición compartida por
toda la empresa, sin `location_id` propio — el local aparece recién en
`purchase_orders`, que sí es location-scoped). `rut` usa el mismo
validador de dígito verificador módulo 11 que `Company`
(`gastroerp.domain.companies.validators.is_valid_rut`), pero sin la
constraint `UNIQUE` global que tiene `companies.rut`: no está especificado
en la spec que el RUT de un proveedor deba ser único (ni globalmente ni
por empresa), y dos empresas distintas del sistema pueden legítimamente
comprarle al mismo proveedor real sin que eso sea un conflicto de datos.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from gastroerp.infrastructure.db.session import Base


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True
    )
    nombre: Mapped[str] = mapped_column(String(255), nullable=False)
    rut: Mapped[str] = mapped_column(String(12), nullable=False)
    condiciones_pago: Mapped[str | None] = mapped_column(String(255), nullable=True)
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
