"""
Modelos ORM de Order, OrderItem, OrderItemModifier y OrderDailyCounter —
06_MODULE_02_SPEC.md §D.

`order_items.recipe_id` apunta a `recipes.id` (módulo Recetas,
10_MODULE_04_SPEC.md §D, Incremento 2 — la FK real se agregó ahora que esa
tabla existe), mismo patrón ya usado en `product_variants.recipe_id`.
Siempre queda `NULL` en este módulo (decisión de la auditoría §3/§10) — es
`send_to_kitchen` (Módulo 04, Incremento 3) quien la fija a la receta
vigente resuelta en el momento de enviar el ítem a comanda.

`order_items.costo_receta_historico` (14_MODULE_06_SPEC.md §D, Módulo 06
Incremento 1) es el snapshot fijo del costo consumido — mismo momento y
mismo `send_to_kitchen` que fija `recipe_id`, pero nunca se recalcula
después (una compra nueva o una edición de receta posterior no lo altera).

`order_item_modifiers.precio_adicional` se copia de `modifiers.precio_adicional`
al agregar el modificador, nunca se recalcula desde el catálogo vigente —
mismo principio de precio histórico fijo que `order_items.precio_unitario`
(corrección de spec post-Incremento 1: la versión original no tenía esta
columna, un gap real detectado al cerrar ese incremento).

`order_daily_counters` es la única tabla del esquema con clave primaria
compuesta (no UUID) — es un contador técnico, no una entidad de negocio con
identidad propia.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from gastroerp.infrastructure.db.session import Base


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True
    )
    location_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("locations.id"), nullable=False, index=True
    )
    table_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tables.id"), nullable=True, index=True
    )
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    numero_diario: Mapped[int] = mapped_column(Integer, nullable=False)
    client_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, unique=True
    )
    estado_servicio: Mapped[str] = mapped_column(String(20), nullable=False, default="abierta")
    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    descuento_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    propina_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0)
    cancellation_reason_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cancellation_reasons.id"), nullable=True
    )
    cancelacion_detalle: Mapped[str | None] = mapped_column(Text, nullable=True)
    anulada_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    anulada_por: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id"), nullable=False, index=True
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("products.id"), nullable=False, index=True
    )
    product_variant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("product_variants.id"), nullable=True, index=True
    )
    client_request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, unique=True
    )
    cantidad: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="nuevo")
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("recipes.id"), nullable=True, index=True
    )
    # Snapshot fijo del costo de receta consumido (14_MODULE_06_SPEC.md §D):
    # SUM(cantidad × costo_unitario) de los inventory_movements
    # VENTA_CONSUMO_RECETA generados por send_to_kitchen para este ítem,
    # mismo principio de histórico fijo que precio_unitario. NULL si
    # tiene_receta=false o no se generó ningún movimiento de consumo — nunca
    # se recalcula después (una compra nueva o una edición de receta
    # posterior no lo altera).
    costo_receta_historico: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 4), nullable=True
    )
    cancellation_reason_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cancellation_reasons.id"), nullable=True
    )
    cancelacion_detalle: Mapped[str | None] = mapped_column(Text, nullable=True)
    comentario: Mapped[str | None] = mapped_column(Text, nullable=True)
    enviado_a_cocina_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    en_preparacion_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    listo_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    entregado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class OrderItemModifier(Base):
    __tablename__ = "order_item_modifiers"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    order_item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("order_items.id"), nullable=False, index=True
    )
    modifier_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("modifiers.id"), nullable=False, index=True
    )
    # Copiado de modifiers.precio_adicional al agregar el modificador, nunca
    # recalculado desde el catálogo vigente (06_MODULE_02_SPEC.md §D,
    # corrección post-Incremento 1: mismo principio de precio histórico fijo
    # que ya aplicaba a order_items.precio_unitario).
    precio_adicional: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class OrderDailyCounter(Base):
    """
    Mecanismo técnico del correlativo diario por local (06_MODULE_02_SPEC.md
    §D) — no es una entidad de negocio, es un contador. Clave primaria
    compuesta `(location_id, fecha)`, incrementada con un UPSERT atómico
    (`INSERT ... ON CONFLICT DO UPDATE`) que Postgres serializa sin necesidad
    de `SELECT ... FOR UPDATE` explícito.
    """

    __tablename__ = "order_daily_counters"

    location_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("locations.id"), primary_key=True
    )
    fecha: Mapped[date] = mapped_column(Date, primary_key=True)
    ultimo_numero: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
