"""
Modelos ORM de Purchase y PurchaseReceiptItem (recepción real de compras)
— 12_MODULE_05_SPEC.md v1.1 §D, Incremento 2.

`Purchase.purchase_order_id` es NULLABLE (D3): una recepción puede
registrarse sin una `purchase_order` previa (compra spot/informal), mismo
efecto de inventario que una recepción con orden. Company/location-scoped
igual que `PurchaseOrder` — `location_id` propio (no derivado de la orden,
necesario para el caso sin orden) y `company_id` propio.

`PurchaseReceiptItem.cantidad_devuelta` acumula devoluciones a proveedor
sobre esta línea (Incremento 3, `DEVOLUCION_COMPRA`, todavía sin escritor
real en este incremento — la columna existe desde ya para no requerir una
migración de esquema aparte cuando se construya la devolución, mismo
criterio ya usado repetidas veces en este módulo para columnas/tipos
reservados).

Insert-only, igual que `InventoryMovement` (principio ya establecido en
todo el sistema): ninguno de los dos modelos define `updated_at` — una vez
registrada una recepción, no se edita, se corrige con una devolución
aparte (Incremento 3).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from gastroerp.infrastructure.db.session import Base


class Purchase(Base):
    __tablename__ = "purchases"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("purchase_orders.id"), nullable=True, index=True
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
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    # Referencia externa (folio de factura/guía del proveedor) — informativa,
    # sin libro contable (§F.7, 01_PRODUCT_REQUIREMENTS.md §8, ya cerrado);
    # mismo criterio de opcionalidad que `payments.numero_operacion`/
    # `.codigo_autorizacion`/`.referencia_transferencia`.
    numero_documento: Mapped[str | None] = mapped_column(String(100), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class PurchaseReceiptItem(Base):
    __tablename__ = "purchase_receipt_items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    purchase_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("purchases.id"), nullable=False, index=True
    )
    ingredient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingredients.id"), nullable=False, index=True
    )
    cantidad_recibida: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    costo_unitario_real: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    # Acumula devoluciones sobre esta línea (D1, Incremento 3) — validado
    # contra `cantidad_recibida - cantidad_devuelta` al devolver, todavía sin
    # ningún escritor real en este incremento.
    cantidad_devuelta: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
