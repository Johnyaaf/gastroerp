"""
Modelos ORM de PurchaseOrder y PurchaseItem — 12_MODULE_05_SPEC.md v1.0 §D,
Incremento 1.

`PurchaseOrder` es **location-scoped** (§D2, mismo criterio que
`ingredient_stocks`/`KitchenStation`): una orden de compra recibe en el
stock de un local específico. `estado` reserva los 5 valores completos del
dominio (`borrador, enviada, recibida_parcial, recibida_completa,
cancelada`, §D) en una sola migración — mismo criterio ya usado en
`inventory_movements.tipo` (10_MODULE_04_SPEC.md §D: sembrar el dominio
completo de una vez evita una migración de tipo después) — pero este
incremento (§K, Incremento 1) solo escribe/transiciona entre
`borrador`/`enviada`/`cancelada`; `recibida_parcial`/`recibida_completa`
quedan reservados para cuando exista `purchases` (Incremento 2). Ver
`domain/purchase_orders/transitions.py` para la matriz real de qué
transición es alcanzable en qué incremento.

`PurchaseItem.cantidad_pedida`/`.costo_unitario_estimado` usan
`Numeric(12, 4)`, mismo criterio de precisión ya usado para
`ingredient_stocks.stock_actual`/`.costo_promedio_ponderado` y
`recipe_items.cantidad` (10_MODULE_04_SPEC.md §D) — más decimales que el
`Numeric(12, 2)` de columnas monetarias finales, para no arrastrar error
de redondeo.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from gastroerp.infrastructure.db.session import Base


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False, index=True
    )
    location_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("locations.id"), nullable=False, index=True
    )
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("suppliers.id"), nullable=False, index=True
    )
    usuario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    # 5 valores reservados del dominio (ver docstring del módulo) — este
    # incremento solo asigna borrador/enviada/cancelada.
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="borrador")
    fecha: Mapped[date] = mapped_column(Date, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class PurchaseItem(Base):
    __tablename__ = "purchase_items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("purchase_orders.id"), nullable=False, index=True
    )
    ingredient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingredients.id"), nullable=False, index=True
    )
    cantidad_pedida: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    costo_unitario_estimado: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
