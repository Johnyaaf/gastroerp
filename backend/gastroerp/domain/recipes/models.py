"""
Modelos ORM de Recipe y RecipeItem — 10_MODULE_04_SPEC.md §D (Incremento 2).

`Recipe` es versionada: crear una receta nueva para un producto es la
versión 1; "editar" nunca muta una versión existente, siempre cierra la
vigente (`vigente_hasta = ahora`) y crea una versión nueva — mismo principio
de precio histórico fijo ya usado en `order_items.precio_unitario`/
`order_item_modifiers.precio_adicional` (una venta que capturó
`recipe_id` no cambia de costo si la receta se edita después).

Sin `company_id`/`location_id` propios (igual que `ProductVariant`): la
empresa se infiere vía `product_id -> products.company_id`, siguiendo el
mismo patrón ya establecido para esa tabla.

Dos constraints de integridad, además de las FK:
- `uq_recipes_product_version`: no puede haber dos versiones con el mismo
  número para un mismo producto.
- `uq_recipes_product_vigente` (índice único parcial, mismo patrón que
  `ProductModifier` en `domain/products/models.py`): a lo sumo una versión
  vigente (`vigente_hasta IS NULL`) por producto — refuerza a nivel de base
  de datos la invariante de versionado, incluso bajo escrituras
  concurrentes (mismo criterio de `SELECT/UPDATE FOR UPDATE` ya aplicado en
  otros módulos para evitar condiciones de carrera).

`RecipeItem` no tiene `updated_at`: nunca se edita en el lugar, sus filas
nacen y mueren junto con la versión de receta a la que pertenecen (mismo
criterio que `OrderItemModifier`, valor inmutable dentro de un agregado
versionado).
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from gastroerp.infrastructure.db.session import Base


class Recipe(Base):
    __tablename__ = "recipes"
    __table_args__ = (
        UniqueConstraint("product_id", "version", name="uq_recipes_product_version"),
        Index(
            "uq_recipes_product_vigente",
            "product_id",
            unique=True,
            postgresql_where=text("vigente_hasta IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    vigente_desde: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    vigente_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rendimiento_porciones: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class RecipeItem(Base):
    __tablename__ = "recipe_items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    recipe_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("recipes.id"), nullable=False, index=True
    )
    ingredient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingredients.id"), nullable=False, index=True
    )
    cantidad: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    unit_of_measure_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("units_of_measure.id"), nullable=False, index=True
    )
    merma_pct: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False, default=0)
    es_opcional: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    es_descontable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
