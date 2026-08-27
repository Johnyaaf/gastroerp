"""
Modelos ORM de ModifierGroup y Modifier — 04_MODULE_01_SPEC.md §D.9,
03_DATABASE.md §3.

`modifiers.ingredient_id` apunta a `ingredients.id` (módulo Inventario,
10_MODULE_04_SPEC.md §D, Incremento 2 de ese módulo — la FK real se agregó
ahora que esa tabla existe; el comentario original decía "Incremento 3" por
error de numeración, corregido acá). A diferencia de
`product_variants.recipe_id`/`order_items.recipe_id`, este campo SÍ está
expuesto en el CRUD desde antes de que la tabla `ingredients` existiera
(`application/modifier_groups/dto.py`) — `create_modifier`/`update_modifier`
ahora validan que el id exista y sea de la misma empresa antes de intentar
el INSERT/UPDATE, para no dejar pasar una `IntegrityError` cruda a un 500.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from gastroerp.infrastructure.db.session import Base


class ModifierGroup(Base):
    __tablename__ = "modifier_groups"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True
    )
    nombre: Mapped[str] = mapped_column(String(255), nullable=False)
    tipo_seleccion: Mapped[str] = mapped_column(String(10), nullable=False)
    obligatorio: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    min_selecciones: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_selecciones: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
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


class Modifier(Base):
    __tablename__ = "modifiers"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    modifier_group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("modifier_groups.id"), nullable=False, index=True
    )
    nombre: Mapped[str] = mapped_column(String(255), nullable=False)
    precio_adicional: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    ingredient_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingredients.id"), nullable=True, index=True
    )
    cantidad_ingrediente: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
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
