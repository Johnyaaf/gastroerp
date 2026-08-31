"""
Modelo ORM de InventoryMovement — 10_MODULE_04_SPEC.md v1.3 §D, §E
(Incremento 3). Insert-only: nunca se hace UPDATE/DELETE físico sobre una
fila ya escrita (principio ya establecido en todo el sistema) — de ahí que
el modelo no tenga `updated_at`, mismo criterio que `OrderItemModifier`.

`ingredient_stock_id` apunta a `ingredient_stocks`, NO a `ingredients`
directamente (corrección v1.3 §D: de ahí se deriva el `location_id` real de
forma inequívoca, ahora que `ingredients` es company-scoped).

Columnas de origen NO polimórficas (FK reales por columna, mismo patrón ya
corregido en la auditoría Code-Ready del Módulo 01): `order_item_id`
(consumo por venta), `purchase_receipt_item_id` (recepción de compras,
tipo `COMPRA` — FK real agregada en 12_MODULE_05_SPEC.md v1.1 §D,
Incremento 2, ahora que `purchase_receipt_items` existe),
`inventory_count_item_id` (reservada, sin tabla de conteo físico todavía —
categoría B, no incluida en este incremento), `cancellation_reason_id`
(motivo obligatorio en ajustes/mermas), `movimiento_reversa_de_id`
(auto-referencia: la reversión de un consumo al cancelar un ítem apunta al
movimiento `VENTA_CONSUMO_RECETA` original — §E.3).

`inventory_count_item_id` sigue siendo UUID simple sin `ForeignKeyConstraint`
(mismo patrón ya usado para `product_variants.recipe_id` antes de que
`recipes` existiera): la tabla de conteo físico todavía no existe en este
esquema (categoría B).
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from gastroerp.infrastructure.db.session import Base

# 10_MODULE_04_SPEC.md §D: los 10 tipos del enum, sembrados todos de una vez
# (evita una migración de tipo después) aunque este incremento solo escriba
# VENTA_CONSUMO_RECETA/MERMA/AJUSTE_POSITIVO — el resto (COMPRA,
# AJUSTE_NEGATIVO, INVENTARIO_FISICO, DEVOLUCION_COMPRA, DEVOLUCION_VENTA,
# TRANSFER_OUT, TRANSFER_IN) quedan reservados para incrementos futuros
# (Compras, Conteo físico/categoría B, Transferencias/D4).
INVENTORY_MOVEMENT_TYPES: tuple[str, ...] = (
    "COMPRA",
    "VENTA_CONSUMO_RECETA",
    "MERMA",
    "AJUSTE_POSITIVO",
    "AJUSTE_NEGATIVO",
    "INVENTARIO_FISICO",
    "DEVOLUCION_COMPRA",
    "DEVOLUCION_VENTA",
    "TRANSFER_OUT",
    "TRANSFER_IN",
)


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ingredient_stock_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingredient_stocks.id"), nullable=False, index=True
    )
    tipo: Mapped[str] = mapped_column(String(30), nullable=False)

    order_item_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("order_items.id"), nullable=True, index=True
    )
    purchase_receipt_item_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("purchase_receipt_items.id"), nullable=True, index=True
    )
    # Reservada: sin ForeignKeyConstraint hasta que esa tabla exista (categoría B).
    inventory_count_item_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    cancellation_reason_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cancellation_reasons.id"), nullable=True
    )
    movimiento_reversa_de_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("inventory_movements.id"), nullable=True, index=True
    )

    cantidad: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    costo_unitario: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    stock_anterior: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    stock_posterior: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)

    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    observacion: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
