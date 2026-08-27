"""
Modelos ORM de Product, ProductVariant y ProductModifier —
04_MODULE_01_SPEC.md §D.7, §D.8, 03_DATABASE.md §3.

`product_variants.recipe_id` apunta a `recipes.id` (módulo Recetas,
10_MODULE_04_SPEC.md §D, Incremento 2 — la FK real se agregó ahora que esa
tabla existe). Sigue sin exposición en el CRUD de variantes
(`application/products/dto.py`/`variants.py`): ningún endpoint la setea
todavía, queda siempre `NULL` en este incremento — es un override opcional
por variante que Incremento 3 (consumo real vía `send_to_kitchen`) es quien
la resuelve y usa (§E.1: "`product_variants.recipe_id` si está seteado, si
no `recipes` activa del `product_id`").

`ProductModifier` es la asociación N a N entre productos (o una variante
específica) y grupos de modificadores (03_DATABASE.md §3). Vive en este
módulo porque el flujo de usuario (04_MODULE_01_SPEC.md §E, "Crear producto")
la ubica como parte de la pantalla de Producto, no de Grupos de Modificadores.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from gastroerp.infrastructure.db.session import Base


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("company_id", "sku", name="uq_products_company_sku"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categories.id"), nullable=False, index=True
    )
    kitchen_station_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kitchen_stations.id"), nullable=True, index=True
    )
    nombre: Mapped[str] = mapped_column(String(255), nullable=False)
    sku: Mapped[str] = mapped_column(String(100), nullable=False)
    precio_venta: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    tiene_receta: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requiere_preparacion: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    disponible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class ProductVariant(Base):
    __tablename__ = "product_variants"
    __table_args__ = (
        UniqueConstraint("product_id", "nombre", name="uq_product_variants_product_nombre"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id"), nullable=False, index=True
    )
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    precio_venta_override: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    sku: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Override opcional de receta por variante (10_MODULE_04_SPEC.md §E.1).
    # Siempre NULL hasta que exista un endpoint que la setee (Incremento 3).
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("recipes.id"), nullable=True, index=True
    )
    kitchen_station_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kitchen_stations.id"), nullable=True, index=True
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


class ProductModifier(Base):
    """
    Asociación N a N entre `products` (o una `product_variant` específica) y
    `modifier_groups`. Cuando `product_variant_id` es NULL, el grupo aplica
    al producto base y a todas sus variantes que no tengan una asociación
    propia. Dos índices únicos parciales evitan duplicados en ambos casos
    (una UniqueConstraint simple no sirve: en SQL, NULL nunca es igual a NULL).
    """

    __tablename__ = "product_modifiers"
    __table_args__ = (
        Index(
            "uq_product_modifiers_product_group_sin_variante",
            "product_id",
            "modifier_group_id",
            unique=True,
            postgresql_where=text("product_variant_id IS NULL"),
        ),
        Index(
            "uq_product_modifiers_product_variant_group",
            "product_id",
            "product_variant_id",
            "modifier_group_id",
            unique=True,
            postgresql_where=text("product_variant_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id"), nullable=False, index=True
    )
    product_variant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("product_variants.id"), nullable=True, index=True
    )
    modifier_group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("modifier_groups.id"), nullable=False, index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
