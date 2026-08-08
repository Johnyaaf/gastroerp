"""
Modelo ORM de Location (local).

Regla de negocio (04_MODULE_01_SPEC.md §F.2): no puede quedar una empresa
sin al menos un local activo. Esa regla NO se implementa como constraint de
base de datos (no es expresable de forma simple), se valida en
application/locations — se deja anotado aquí para que quien lea el modelo
no asuma que la integridad está garantizada solo por el esquema.

`UniqueConstraint(company_id, nombre)` sí es constraint de base de datos
(agregada en el Incremento 2 junto con el CRUD de locales, 04_MODULE_01_SPEC.md
§F.1 "nombre obligatorio y único por empresa").
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID

from gastroerp.infrastructure.db.session import Base


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = (
        UniqueConstraint("company_id", "nombre", name="uq_locations_company_nombre"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True
    )
    nombre: Mapped[str] = mapped_column(String(255), nullable=False)
    direccion: Mapped[str | None] = mapped_column(String(500), nullable=True)
    moneda: Mapped[str] = mapped_column(String(3), nullable=False, default="CLP")
    zona_horaria: Mapped[str] = mapped_column(
        String(50), nullable=False, default="America/Santiago"
    )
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
